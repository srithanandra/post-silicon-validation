"""TestPlan Agent — the overall strategy.

Turns the user's intent + retrieved datasheet context + the active model into a
test STRATEGY (which peripherals/areas, priority, depth). It does not emit
Checks/Groups yet — that is TestModule/TestCase's job. Output is plan.json in
the per-run dir.
"""
from __future__ import annotations

import json

from .base import LLMAgent, RunContext, StepOutput, StepRecord
from .llm import strip_fences

_SYSTEM = """You are the TestPlan agent for a post-silicon validation tool. Produce a
test STRATEGY for the given MCU, grounded ONLY in the provided datasheet context.
Output ONLY valid JSON (no markdown fences) of the form:
{
  "objectives": ["..."],
  "modules": [
    {"peripheral_id": "rcc", "name": "Clock (RCC)", "priority": 1,
     "depth": "smoke|full", "rationale": "..."}
  ],
  "out_of_scope": ["..."]
}
Rules:
- Prefer digitally verifiable areas: device identity, memory map, register reset values.
- peripheral_id is a short lowercase slug. Keep modules to what the context supports.
"""


class TestPlanAgent(LLMAgent):
    name = "testplan"
    system_prompt = _SYSTEM

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        intent = step.params.get("intent") or "Validate the device against its datasheet"
        peripheral_id = step.params.get("peripheral_id")
        ctx.blackboard["intent"] = intent

        model = ctx.load_active_model()
        context = ctx.blackboard.get("kb_context")
        if context is None and ctx.kb is not None:
            context = ctx.kb.search(peripheral_id or intent).get("context", "")

        user = (
            f"Intent: {intent}\n"
            f"Target: {model.target_name} ({model.family}); reference {model.reference}.\n"
            + (f"Scope to peripheral: {peripheral_id}.\n" if peripheral_id else "")
            + f"\nDatasheet context:\n{context or '(none available)'}\n"
        )
        try:
            raw = self.call(ctx, user, max_tokens=2048)
            plan = json.loads(strip_fences(raw))
        except RuntimeError as exc:
            return StepOutput.failed(f"LLM error: {exc}")
        except (json.JSONDecodeError, ValueError) as exc:
            return StepOutput.failed(f"could not parse strategy JSON: {exc}")

        (ctx.run_dir / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        ctx.blackboard["plan"] = plan
        modules = plan.get("modules", [])
        ctx.log(f"strategy: {len(modules)} module(s)", step.id)
        return StepOutput.ok(f"strategy with {len(modules)} module(s)",
                             artifact_refs=[str(ctx.run_dir / "plan.json")],
                             payload={"modules": [m.get("peripheral_id") for m in modules]})
