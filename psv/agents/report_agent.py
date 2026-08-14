"""Report Agent — writes up the results.

Owns the canonical report write (Execution hands off the RunResult on the
blackboard). Reuses psv/report/reporter.py verbatim; the report JSON is
extended additively with the originating run_id (backward compatible — existing
readers ignore unknown keys). The optional LLM narrative is deferred to a later
part; this deterministic core is all Part 1 needs.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..config import report_dir
from ..report.reporter import to_dict, write_json, write_markdown
from .base import Agent, RunContext, StepOutput, StepRecord


class ReportAgent(Agent):
    name = "report"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        result = ctx.blackboard.get("run_result")
        if result is None:
            return StepOutput.failed("no run_result on blackboard (execution must run first)")
        probe_label = ctx.blackboard.get("probe_label")

        ts = datetime.now(timezone.utc)
        iso = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
        stamp = ts.strftime("%Y%m%dT%H%M%SZ")
        slug = result.target_name.replace("/", "_").replace(" ", "_")
        rdir = report_dir()

        json_path = write_json(result, rdir / f"{slug}_{stamp}.json", timestamp=iso, probe=probe_label)
        md_path = write_markdown(result, rdir / f"{slug}_{stamp}.md", timestamp=iso, probe=probe_label)

        # Additive run_id correlation — re-read + rewrite the JSON with the key.
        payload = to_dict(result, iso, probe_label)
        payload["run_id"] = ctx.run_id
        json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        ctx.blackboard["report_payload"] = payload
        ctx.blackboard["report_files"] = {"json": json_path.name, "markdown": md_path.name}
        ctx.log(f"wrote report {json_path.name}", step.id)
        return StepOutput.ok(
            f"report written: {json_path.name}",
            artifact_refs=[str(json_path), str(md_path)],
            payload={"report_files": ctx.blackboard["report_files"],
                     "overall": payload["summary"]["overall"]},
        )
