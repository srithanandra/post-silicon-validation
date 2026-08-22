"""A trivial agent used to prove the framework plumbing (Phase 1 skeleton test)."""
from __future__ import annotations

from .base import Agent, RunContext, StepOutput, StepRecord


class NoOpAgent(Agent):
    name = "noop"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        ctx.log(f"noop step {step.seq} ran", step.id)
        return StepOutput.ok("noop", payload={"echo": step.params})
