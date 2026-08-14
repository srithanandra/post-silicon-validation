"""Orchestrator — realises a Planner plan as a driven run.

Persists the plan, then drives steps in order on a BACKGROUND worker thread
(LLM/hardware steps block for tens of seconds and must never run on the request
event loop). Pauses at approval gates, maps a FAILED step to a FAILED run, and
emits one event per transition for the SSE/poll surface.

Concurrency: a single-worker executor enforces one active run per process
(single-active-run-per-project, the Part-1 default). Domain state lives in files;
only coordination state is in SQLite (see store.py).
"""
from __future__ import annotations

import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

from ..config import project_id, runs_dir
from .base import RunContext, StepRecord
from .lifecycle import STEP_TERMINAL, EventKind, RunStatus, StepStatus
from .llm import llm_call
from .planner import build_plan
from .registry import get_agent, load_builtin_agents
from .store import RunStore


class Orchestrator:
    def __init__(self, store: RunStore | None = None) -> None:
        self.store = store or RunStore()
        self.store.init_db()
        load_builtin_agents()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="psv-orch")
        self._cancelled: set[str] = set()
        self._lock = threading.Lock()

    # ---- public API -----------------------------------------------------
    def start_run(self, intent: str, options: dict | None = None) -> dict:
        from ..project import ensure_project
        ensure_project()
        plan = build_plan(intent, options or {})
        self.store.create_run(plan.run_id, project_id(), intent,
                              plan_json=_json(plan.to_json()), status=RunStatus.PLANNING.value)
        self.store.add_steps([
            {"id": s.id, "run_id": plan.run_id, "seq": s.seq, "agent_name": s.agent_name,
             "status": StepStatus.QUEUED.value, "params": s.params,
             "depends_on": s.depends_on, "needs_approval": s.needs_approval}
            for s in plan.steps
        ])
        self._executor.submit(self._drive, plan.run_id)
        return {"run_id": plan.run_id, "status": RunStatus.PLANNING.value, "plan": plan.to_json()}

    def cancel(self, run_id: str) -> bool:
        run = self.store.get_run(run_id)
        if not run or run["status"] in {s.value for s in (RunStatus.DONE, RunStatus.FAILED, RunStatus.CANCELLED)}:
            return False
        with self._lock:
            self._cancelled.add(run_id)
        return True

    def approve(self, run_id: str, step_id: str, decision: str, by: str = "user") -> bool:
        """Resume a run paused at an approval gate. Server-enforced — the caller
        cannot skip the gate, only approve or reject the paused step."""
        from datetime import datetime, timezone
        run = self.store.get_run(run_id)
        if not run or run["status"] != RunStatus.WAITING_APPROVAL.value:
            return False
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if decision == "approve":
            self.store.update_step(step_id, approved_by=by, approved_utc=now,
                                   status=StepStatus.QUEUED.value)
            self.store.update_run(run_id, status=RunStatus.RUNNING.value)
            self.store.append_event(run_id, step_id, EventKind.STATUS_CHANGE.value,
                                    {"step_status": "approved"})
            self._executor.submit(self._drive, run_id)
        else:
            self.store.update_step(step_id, status=StepStatus.SKIPPED.value)
            self._finish(run_id, RunStatus.FAILED, "step rejected by user")
        return True

    # ---- worker ---------------------------------------------------------
    def _drive(self, run_id: str) -> None:
        try:
            self._run_loop(run_id)
        except Exception:  # noqa: BLE001 — never let a worker die silently
            self.store.append_event(run_id, None, EventKind.ERROR.value,
                                    {"error": traceback.format_exc()})
            self._finish(run_id, RunStatus.FAILED, "orchestrator crashed")

    def _run_loop(self, run_id: str) -> None:
        self.store.update_run(run_id, status=RunStatus.RUNNING.value)
        run_dir = runs_dir() / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        from .knowledge_base import KnowledgeBase
        ctx = RunContext(run_id=run_id, project_id=project_id(), store=self.store,
                         run_dir=run_dir, options={}, llm=llm_call, kb=KnowledgeBase())

        for step in self.store.get_steps(run_id):
            if step["status"] in {s.value for s in STEP_TERMINAL}:
                continue  # already handled (resume path)

            if run_id in self._cancelled:
                self.store.update_step(step["id"], status=StepStatus.SKIPPED.value)
                self._finish(run_id, RunStatus.CANCELLED, "cancelled by user")
                return

            # Approval gate: pause BEFORE executing until explicitly approved.
            if step["needs_approval"] and not step.get("approved_utc"):
                self.store.update_step(step["id"], status=StepStatus.WAITING_APPROVAL.value)
                self.store.update_run(run_id, status=RunStatus.WAITING_APPROVAL.value,
                                      current_step_id=step["id"])
                self.store.append_event(run_id, step["id"], EventKind.APPROVAL_REQUEST.value,
                                        {"agent": step["agent_name"], "seq": step["seq"]})
                return  # paused; approve() re-drives

            self._execute_step(ctx, run_id, step)
            latest = self.store.get_run(run_id)
            if latest and latest["status"] == RunStatus.FAILED.value:
                return  # a step failed the run

        self._finish(run_id, RunStatus.DONE, None)

    def _execute_step(self, ctx: RunContext, run_id: str, step: dict) -> None:
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.store.update_step(step["id"], status=StepStatus.RUNNING.value, started_utc=now)
        self.store.update_run(run_id, current_step_id=step["id"])
        self.store.append_event(run_id, step["id"], EventKind.STATUS_CHANGE.value,
                                {"agent": step["agent_name"], "step_status": "running"})

        record = StepRecord(id=step["id"], run_id=run_id, seq=step["seq"],
                            agent_name=step["agent_name"], params=step["params"],
                            depends_on=step["depends_on"], needs_approval=step["needs_approval"])
        fin = datetime.now(timezone.utc)
        try:
            out = get_agent(step["agent_name"]).run(ctx, record)
        except Exception as exc:  # noqa: BLE001 — agent bug -> failed step, not dead worker
            self.store.update_step(step["id"], status=StepStatus.FAILED.value,
                                   error=f"{type(exc).__name__}: {exc}",
                                   finished_utc=_now())
            self.store.append_event(run_id, step["id"], EventKind.ERROR.value,
                                    {"error": traceback.format_exc()})
            self._finish(run_id, RunStatus.FAILED, f"step '{step['agent_name']}' raised")
            return

        self.store.update_step(step["id"], status=out.status.value, summary=out.summary,
                               error=out.error, output_refs=out.artifact_refs,
                               finished_utc=_now())
        self.store.append_event(run_id, step["id"], EventKind.STATUS_CHANGE.value,
                                {"agent": step["agent_name"], "step_status": out.status.value,
                                 "summary": out.summary, **({"error": out.error} if out.error else {})})
        for ref in out.artifact_refs:
            self.store.append_event(run_id, step["id"], EventKind.ARTIFACT.value, {"path": ref})
        if out.status == StepStatus.FAILED:
            self._finish(run_id, RunStatus.FAILED, out.error or "step failed")

    def _finish(self, run_id: str, status: RunStatus, error: str | None) -> None:
        self.store.update_run(run_id, status=status.value, error=error)
        self.store.append_event(run_id, None, EventKind.DONE.value,
                                {"status": status.value, **({"error": error} if error else {})})
        with self._lock:
            self._cancelled.discard(run_id)

    def reconcile_on_startup(self) -> int:
        return self.store.reconcile_startup()


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _json(obj) -> str:
    import json
    return json.dumps(obj)


_ORCH: Orchestrator | None = None


def get_orchestrator() -> Orchestrator:
    global _ORCH
    if _ORCH is None:
        _ORCH = Orchestrator()
    return _ORCH
