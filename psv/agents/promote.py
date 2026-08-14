"""Promote Agent — human-approved activation of a generated draft.

This step carries needs_approval=True, so the Orchestrator pauses the run at
WAITING_APPROVAL before it runs; it executes only after an explicit approve.
It re-validates the per-run draft, then mirrors the existing /api/model/activate
primitive: stage to the global draft path, then copy over the active model.
The draft lives on disk (run_dir), so it survives the approval pause/resume.
"""
from __future__ import annotations

import shutil

from ..config import active_model_path, draft_model_path
from ..model.loader import ModelError, load_model
from .base import Agent, RunContext, StepOutput, StepRecord
from .draft import draft_path


class PromoteAgent(Agent):
    name = "promote"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        p = draft_path(ctx)
        if not p.exists():
            return StepOutput.failed("no draft to promote")
        try:
            model = load_model(p)  # never promote an invalid model
        except ModelError as exc:
            return StepOutput.failed(f"cannot promote invalid draft: {exc}")

        global_draft = draft_model_path()
        global_draft.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, global_draft)
        shutil.copy(p, active_model_path())

        n = len(model.all_checks())
        ctx.log(f"promoted {n} check(s) to the active model", step.id)
        return StepOutput.ok(f"promoted {n} check(s) to active model",
                             artifact_refs=[str(active_model_path())],
                             payload={"checks": n, "groups": len(model.groups)})
