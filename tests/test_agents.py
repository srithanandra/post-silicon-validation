"""Part-1 agent-framework tests. Self-running (no pytest dependency), matching
tests/test_engine.py's style. Each test runs against a hermetic temp ROOT so it
never touches the real project DB, reports, or model.
"""
import sys
import time
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psv.config as cfg  # noqa: E402
from psv.agents.store import RunStore  # noqa: E402
from psv.agents import planner, plans  # noqa: E402
from psv.agents.lifecycle import RunStatus, StepStatus, can_transition  # noqa: E402
from psv.transport.mock_transport import MockTransport  # noqa: E402


class TempRoot:
    """Redirect all PSV file/DB paths under a throwaway dir for the test."""
    def __enter__(self):
        self._old_root = cfg.ROOT
        self.dir = Path(tempfile.mkdtemp(prefix="psv-test-"))
        cfg.ROOT = self.dir
        return self

    def __exit__(self, *exc):
        cfg.ROOT = self._old_root
        shutil.rmtree(self.dir, ignore_errors=True)


def _wait_terminal(store, run_id, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = store.get_run(run_id)
        if run and run["status"] in {"DONE", "FAILED", "CANCELLED"}:
            return run
        time.sleep(0.1)
    raise AssertionError(f"run {run_id} did not finish within {timeout}s")


def test_lifecycle_transitions():
    assert can_transition(RunStatus.RUNNING, RunStatus.DONE)
    assert can_transition(RunStatus.RUNNING, RunStatus.WAITING_APPROVAL)
    assert can_transition(RunStatus.WAITING_APPROVAL, RunStatus.RUNNING)
    assert not can_transition(RunStatus.DONE, RunStatus.RUNNING)
    assert not can_transition(RunStatus.FAILED, RunStatus.DONE)


def test_planner_templates():
    p = planner.build_plan("run the active model", {"mock": True})
    assert [s.agent_name for s in p.steps] == ["execution", "report", "memory"]
    # linear depends_on chain
    assert p.steps[0].depends_on == []
    assert p.steps[1].depends_on == [p.steps[0].id]
    # execution carries the mock flag through
    assert p.steps[0].params["mock"] is True
    assert planner.build_plan("noop skeleton", {}).steps[0].agent_name == "noop"


def test_store_roundtrip():
    with TempRoot():
        store = RunStore()
        store.init_db()
        store.create_run("r1", "proj", "intent", plan_json="{}", status="PLANNING")
        store.add_steps([{"id": "s1", "run_id": "r1", "seq": 0, "agent_name": "noop",
                          "status": "QUEUED", "params": {"a": 1}, "depends_on": []}])
        e1 = store.append_event("r1", "s1", "log", {"message": "hi"})
        e2 = store.append_event("r1", "s1", "status_change", {"step_status": "running"})
        assert e2 > e1
        # cursor-based tailing
        assert len(store.events_since("r1", 0)) == 2
        assert len(store.events_since("r1", e1)) == 1
        store.update_step("s1", status="SUCCEEDED", output_refs=["/tmp/x.json"])
        steps = store.get_steps("r1")
        assert steps[0]["status"] == "SUCCEEDED"
        assert steps[0]["output_refs"] == ["/tmp/x.json"]
        assert steps[0]["params"] == {"a": 1}


def test_mock_run_end_to_end():
    with TempRoot() as tr:
        from psv.agents.orchestrator import Orchestrator
        orch = Orchestrator(store=RunStore())
        res = orch.start_run("run the active model", {"mock": True})
        run = _wait_terminal(orch.store, res["run_id"])
        assert run["status"] == "DONE", run
        steps = orch.store.get_steps(res["run_id"])
        assert [s["status"] for s in steps] == ["SUCCEEDED"] * 3
        # report + memory artifacts exist under the temp root
        assert list((tr.dir / "reports").glob("*.json")), "no report written"
        assert list((tr.dir / "projects").rglob("knowledge/memory/*.json")), "no memory digest"


def test_failing_checks_still_complete_run(monkeypatch=None):
    """A run whose checks FAIL is a SUCCESSFUL run (DONE), not an orchestration
    error — the clone-chip invariant, verified deterministically via a mock."""
    with TempRoot():
        import psv.agents.execution as execution
        from psv.agents.orchestrator import Orchestrator

        # Seeded model is the 3-check datasheet (genuine C8 expectations).
        # Feed it clone values: rev_id=0x0000 and flash=128 -> 1 PASS / 2 FAIL.
        clone_mem = {0xE0042000: (0x0000 << 16) | 0x410, 0x1FFFF7E0: 128}
        orig = execution._build_transport
        execution._build_transport = lambda mock, model: (MockTransport(clone_mem), "mock")
        try:
            orch = Orchestrator(store=RunStore())
            res = orch.start_run("run", {"mock": True})
            run = _wait_terminal(orch.store, res["run_id"])
        finally:
            execution._build_transport = orig

        assert run["status"] == "DONE", f"run with FAILs must be DONE, got {run['status']}"
        steps = orch.store.get_steps(res["run_id"])
        assert all(s["status"] == "SUCCEEDED" for s in steps), steps
        # execution summary reflects the 1 PASS / 2 FAIL split
        exec_step = steps[0]
        assert "1 pass" in exec_step["summary"] and "2 fail" in exec_step["summary"], exec_step["summary"]


if __name__ == "__main__":
    import traceback
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    raise SystemExit(1 if failures else 0)
