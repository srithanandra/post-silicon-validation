"""Memory Agent — remembers this run.

Deterministic digest of the RunResult written to knowledge/memory/<run_id>.json.
It captures the failing + INDETERMINATE checks (with expected/actual/citation)
and provenance pointers, so the Curator (Part 3) and a run-history UI have a
compact, queryable record. INDETERMINATE is preserved as distinct from FAIL.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..config import memory_dir
from ..engine.runner import Status
from .base import Agent, RunContext, StepOutput, StepRecord


def _rows(result, status: Status) -> list[dict]:
    return [
        {
            "check_id": r.check_id,
            "name": r.name,
            "group": r.group_id,
            "expected": r.expected,
            "actual": r.actual,
            "actual_hex": None if r.actual is None else f"0x{r.actual:X}",
            "citation": r.citation,
            "detail": r.detail,
        }
        for r in result.results if r.status is status
    ]


class MemoryAgent(Agent):
    name = "memory"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        result = ctx.blackboard.get("run_result")
        if result is None:
            return StepOutput.failed("no run_result on blackboard (execution must run first)")

        mdir = memory_dir()
        mdir.mkdir(parents=True, exist_ok=True)
        entry = {
            "schema": "psv.memory/v1",
            "run_id": ctx.run_id,
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "probe": ctx.blackboard.get("probe_label"),
            "target": {"name": result.target_name, "family": result.family,
                       "reference": result.reference},
            "summary": {"total": len(result.results), **result.counts,
                        "overall": "PASS" if result.passed else "FAIL"},
            "failures": _rows(result, Status.FAIL),
            "indeterminate": _rows(result, Status.INDETERMINATE),
            "report_files": ctx.blackboard.get("report_files", {}),
            "provenance": {"initiated_by": "agent-run", "run_id": ctx.run_id},
        }
        path = mdir / f"{ctx.run_id}.json"
        path.write_text(json.dumps(entry, indent=2), encoding="utf-8")
        ctx.log(f"recorded memory digest {path.name}", step.id)
        return StepOutput.ok(f"memory digest recorded ({len(entry['failures'])} failures)",
                             artifact_refs=[str(path)],
                             payload={"memory_file": path.name})
