"""CodeFix Propose (LLM, inert) and Apply (deterministic, approval-gated).

Propose never writes the active model. Apply requires confirm:true (or an
Orchestrator approval pause) and auto-rolls back if the mock-oracle is not
satisfied. INDETERMINATE never counts as pass.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from ..config import (
    active_model_path,
    firmware_writes_enabled,
    proposals_dir,
    psv_source_fixes_enabled,
)
from ..engine.runner import Status, run as engine_run
from ..mock_memory import build_mock_memory
from ..model.loader import ModelError, load_model
from ..transport.mock_transport import MockTransport
from .base import Agent, LLMAgent, RunContext, StepOutput, StepRecord
from .llm import strip_fences

_SYSTEM = """You are the CodeFix Propose agent for a post-silicon validation tool.
Given the current datasheet YAML model and failing checks, produce a CORRECTED
model that stays read-only and well-formed.

Output ONLY valid YAML (no markdown fences) in the same shape as the input model:
target / metadata / groups / checks with access.op in {read8,read16,read32},
expect as exactly one of equals|one_of|in_range, and a citation on every check.

Rules:
- ONLY read8, read16, read32. No writes.
- Prefer tightening citations and fixing wrong addresses/masks over loosening
  an expectation. If the silicon value is a documented valid code, widen
  one_of rather than inventing a new address.
- Keep previously-passing checks unchanged unless they are internally inconsistent.
- Do not invent addresses not supported by the citations.
"""


class FixTarget(str, Enum):
    TEST_MODEL = "TEST_MODEL"
    FIRMWARE_CONFIG = "FIRMWARE_CONFIG"
    PSV_SOURCE = "PSV_SOURCE"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _unified_diff(old: str, new: str) -> str:
    return "".join(difflib.unified_diff(
        old.splitlines(keepends=True),
        new.splitlines(keepends=True),
        fromfile="model.yaml",
        tofile="proposed.yaml",
    ))


def target_enabled(target: FixTarget) -> bool:
    if target is FixTarget.TEST_MODEL:
        return True
    if target is FixTarget.FIRMWARE_CONFIG:
        return firmware_writes_enabled()
    if target is FixTarget.PSV_SOURCE:
        return psv_source_fixes_enabled()
    return False


def proposal_path(proposal_id: str) -> Path:
    return proposals_dir() / f"{proposal_id}.json"


def load_proposal(proposal_id: str) -> dict[str, Any]:
    path = proposal_path(proposal_id)
    if not path.exists():
        raise FileNotFoundError(proposal_id)
    return json.loads(path.read_text(encoding="utf-8"))


def list_proposals() -> list[dict[str, Any]]:
    d = proposals_dir()
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob("*.json"), reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append({
                "id": data.get("id", p.stem),
                "status": data.get("status"),
                "target": data.get("target"),
                "created_utc": data.get("created_utc"),
                "rationale": data.get("rationale"),
                "targeted_check_ids": data.get("targeted_check_ids", []),
            })
        except (json.JSONDecodeError, OSError):
            continue
    return out


def _write_proposal(data: dict[str, Any]) -> Path:
    d = proposals_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = proposal_path(data["id"])
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return path


def _failing_from_ctx(ctx: RunContext) -> tuple[list[str], list[str], list[dict]]:
    """Return (targeted_fail_ids, previously_passing_ids, fail_rows)."""
    result = ctx.blackboard.get("run_result")
    if result is not None:
        fails = [r for r in result.results if r.status is Status.FAIL]
        passes = [r.check_id for r in result.results if r.status is Status.PASS]
        rows = [{
            "check_id": r.check_id, "name": r.name, "expected": r.expected,
            "actual": r.actual, "citation": r.citation, "detail": r.detail,
        } for r in fails]
        return [r.check_id for r in fails], passes, rows

    from ..catalog import latest_report
    report = latest_report()
    if not report:
        return [], [], []
    results = report.get("results") or []
    fails = [r for r in results if r.get("status") == "FAIL"]
    passes = [r["check_id"] for r in results if r.get("status") == "PASS"]
    return [r["check_id"] for r in fails], passes, fails


def propose_model_fix(
    proposed_yaml: str,
    *,
    rationale: str = "",
    citations: list[str] | None = None,
    targeted_check_ids: list[str] | None = None,
    previously_passing_ids: list[str] | None = None,
    target: FixTarget = FixTarget.TEST_MODEL,
) -> dict[str, Any]:
    """Validate proposed YAML and persist an inert proposal. Never writes active."""
    if not target_enabled(target):
        raise PermissionError(f"fix target {target.value} is disabled")

    active = active_model_path()
    active_text = active.read_text(encoding="utf-8") if active.exists() else ""
    tmp = proposals_dir() / f".validate-{uuid.uuid4().hex}.yaml"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp.write_text(proposed_yaml, encoding="utf-8")
        load_model(tmp)  # rejects writes / malformed shape
    except ModelError as exc:
        raise ModelError(f"proposed model invalid: {exc}") from exc
    finally:
        tmp.unlink(missing_ok=True)

    pid = uuid.uuid4().hex
    data = {
        "schema": "psv.proposal/v1",
        "id": pid,
        "status": "proposed",
        "target": target.value,
        "created_utc": _now(),
        "rationale": rationale,
        "citations": citations or [],
        "targeted_check_ids": targeted_check_ids or [],
        "previously_passing_ids": previously_passing_ids or [],
        "diff": _unified_diff(active_text, proposed_yaml),
        "proposed_yaml": proposed_yaml,
        "active_yaml_sha": _sha(active_text),
        "apply_result": None,
    }
    _write_proposal(data)
    return data


def oracle_ok(proposed_yaml: str, targeted: list[str], previously_passing: list[str]) -> tuple[bool, str]:
    tmp = proposals_dir() / f".oracle-{uuid.uuid4().hex}.yaml"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(proposed_yaml, encoding="utf-8")
    try:
        model = load_model(tmp)
    except ModelError as exc:
        tmp.unlink(missing_ok=True)
        return False, f"proposed model invalid: {exc}"
    transport = MockTransport(build_mock_memory(model))
    try:
        with transport:
            result = engine_run(transport, model)
    finally:
        tmp.unlink(missing_ok=True)

    by_id = {r.check_id: r for r in result.results}

    def _pass(cid: str) -> bool:
        r = by_id.get(cid)
        return r is not None and r.status is Status.PASS

    for cid in targeted:
        if cid not in by_id:
            return False, f"targeted check '{cid}' missing from proposed model"
        if not _pass(cid):
            return False, f"targeted check '{cid}' is {by_id[cid].status.value} (INDETERMINATE/FAIL never count as pass)"
    for cid in previously_passing:
        if cid in by_id and not _pass(cid):
            return False, f"regression: previously-passing '{cid}' is {by_id[cid].status.value}"
    return True, "oracle satisfied"


def apply_proposal(proposal_id: str, *, confirm: bool) -> dict[str, Any]:
    """Promote a TEST_MODEL proposal with backup + mock-oracle rollback.

    `confirm` is server-enforced. Disabled targets never apply.
    """
    if not confirm:
        raise PermissionError("apply requires confirm:true")

    data = load_proposal(proposal_id)
    target = FixTarget(data.get("target", FixTarget.TEST_MODEL.value))
    if not target_enabled(target):
        raise PermissionError(f"fix target {target.value} is disabled")
    if target is not FixTarget.TEST_MODEL:
        raise PermissionError(f"apply is only implemented for TEST_MODEL (got {target.value})")
    if data.get("status") != "proposed":
        raise ValueError(f"proposal is {data.get('status')}, not proposed")

    active = active_model_path()
    backup = active.with_suffix(".yaml.bak")
    lock = active.parent / "apply.lock"
    if lock.exists():
        raise RuntimeError("another apply is in progress")
    lock.write_text(_now(), encoding="utf-8")
    try:
        original = active.read_text(encoding="utf-8") if active.exists() else ""
        backup.write_text(original, encoding="utf-8")

        proposed = data["proposed_yaml"]
        ok, reason = oracle_ok(
            proposed,
            data.get("targeted_check_ids") or [],
            data.get("previously_passing_ids") or [],
        )
        if not ok:
            data["status"] = "rolled_back"
            data["apply_result"] = {"ok": False, "rolled_back": True, "reason": reason}
            _write_proposal(data)
            return data["apply_result"] | {"proposal_id": proposal_id, "status": data["status"]}

        tmp = active.with_suffix(".yaml.tmp")
        tmp.write_text(proposed, encoding="utf-8")
        os.replace(tmp, active)

        # Re-run oracle against the now-active file (same mock). If this fails,
        # restore backup — belt and suspenders after the promote.
        ok2, reason2 = oracle_ok(
            proposed,
            data.get("targeted_check_ids") or [],
            data.get("previously_passing_ids") or [],
        )
        if not ok2:
            active.write_text(original, encoding="utf-8")
            data["status"] = "rolled_back"
            data["apply_result"] = {"ok": False, "rolled_back": True, "reason": reason2}
            _write_proposal(data)
            return data["apply_result"] | {"proposal_id": proposal_id, "status": data["status"]}

        data["status"] = "applied"
        data["apply_result"] = {"ok": True, "rolled_back": False, "reason": reason}
        _write_proposal(data)
        return data["apply_result"] | {"proposal_id": proposal_id, "status": data["status"]}
    finally:
        lock.unlink(missing_ok=True)


class CodeFixProposeAgent(LLMAgent):
    name = "codefix_propose"
    system_prompt = _SYSTEM

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        targeted, passing, fail_rows = _failing_from_ctx(ctx)
        if step.params.get("proposed_yaml"):
            yaml_text = step.params["proposed_yaml"]
            rationale = step.params.get("rationale") or "caller-supplied draft"
        elif not targeted:
            ctx.blackboard["proposal_id"] = None
            return StepOutput.ok("no FAIL checks to fix")
        else:
            active_text = active_model_path().read_text(encoding="utf-8")
            user = (
                f"Failing checks:\n{json.dumps(fail_rows, indent=2)}\n\n"
                f"Current model.yaml:\n{active_text}"
            )
            yaml_text = strip_fences(self.call(ctx, user, max_tokens=8192))
            rationale = "LLM-proposed TEST_MODEL fix for failing checks"

        try:
            prop = propose_model_fix(
                yaml_text,
                rationale=rationale,
                citations=[r.get("citation", "") for r in fail_rows if r.get("citation")],
                targeted_check_ids=targeted,
                previously_passing_ids=passing,
            )
        except ModelError as exc:
            return StepOutput.failed(str(exc))
        except PermissionError as exc:
            return StepOutput.failed(str(exc))

        ctx.blackboard["proposal_id"] = prop["id"]
        (ctx.run_dir / "proposal_id.txt").write_text(prop["id"], encoding="utf-8")
        ctx.log(f"proposed fix {prop['id']} ({len(prop['diff'])} diff chars)", step.id)
        return StepOutput.ok(
            f"proposed inert fix {prop['id']}",
            artifact_refs=[str(proposal_path(prop["id"]))],
            payload={"proposal_id": prop["id"], "diff": prop["diff"],
                     "targeted_check_ids": targeted},
        )


class CodeFixApplyAgent(Agent):
    name = "codefix_apply"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        pid = step.params.get("proposal_id") or ctx.blackboard.get("proposal_id")
        if not pid:
            marker = ctx.run_dir / "proposal_id.txt"
            if marker.exists():
                pid = marker.read_text(encoding="utf-8").strip()
        if not pid:
            return StepOutput.ok("nothing to apply")
        try:
            # Orchestrator already paused for approval; that is the confirm.
            result = apply_proposal(pid, confirm=True)
        except (PermissionError, ValueError, FileNotFoundError, RuntimeError) as exc:
            return StepOutput.failed(str(exc))
        if not result.get("ok"):
            return StepOutput.failed(result.get("reason") or "oracle rejected apply")
        return StepOutput.ok(f"applied proposal {pid}",
                             artifact_refs=[str(active_model_path())],
                             payload=result)
