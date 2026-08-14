"""TestModule Agent — splits the strategy into areas to test.

Expands each planned module into a PSV Group skeleton (a module == a Group ==
a peripheral). Emits the full draft model shape (target + metadata + groups)
with empty checks[]; TestCase fills the checks. Writes run_dir/model.draft.yaml.
"""
from __future__ import annotations

import yaml

from .base import LLMAgent, RunContext, StepOutput, StepRecord
from .draft import save_draft
from .llm import strip_fences

_SYSTEM = """You are the TestModule agent. Given a target MCU and a test strategy,
emit GROUP SKELETONS for a post-silicon validation model. Output ONLY valid YAML
(no fences) of the form:

target:
  name: ...
  family: ...
  reference: ...
metadata:
  core: ...
  max_clock: ...
  flash: ...
  ram: ...
  package: ...
groups:
  - id: <slug>
    name: ...
    category: System|Memory Interfaces|Communication|Analog|Timers
    peripheral_id: <slug>
    color: blue|green|purple|amber|cyan
    bus: ...
    instance: ...
    base_address: "0x........"
    checks: []            # leave empty; TestCase fills these

Rules:
- One group per strategy module. Do NOT invent checks here (checks: []).
- Copy target/metadata faithfully from what you are given.
"""


class TestModuleAgent(LLMAgent):
    name = "testmodule"
    system_prompt = _SYSTEM

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        plan = ctx.blackboard.get("plan")
        if not plan:
            return StepOutput.failed("no strategy on blackboard (testplan must run first)")
        model = ctx.load_active_model()
        meta = model.metadata

        user = (
            f"Target:\n  name: {model.target_name}\n  family: {model.family}\n"
            f"  reference: {model.reference}\n"
            f"Metadata: core={meta.core}, max_clock={meta.max_clock}, flash={meta.flash}, "
            f"ram={meta.ram}, package={meta.package}\n\n"
            f"Strategy modules (make one group each):\n{yaml.safe_dump(plan.get('modules', []))}"
        )
        try:
            raw = self.call(ctx, user, max_tokens=2048)
            data = yaml.safe_load(strip_fences(raw))
        except RuntimeError as exc:
            return StepOutput.failed(f"LLM error: {exc}")
        except yaml.YAMLError as exc:
            return StepOutput.failed(f"could not parse module YAML: {exc}")

        if not isinstance(data, dict) or not data.get("groups"):
            return StepOutput.failed("module output missing 'groups'")
        # Ensure every group starts with an empty checks list.
        for g in data["groups"]:
            g.setdefault("checks", [])
        save_draft(ctx, data)
        ctx.log(f"draft scaffolded with {len(data['groups'])} group(s)", step.id)
        return StepOutput.ok(f"{len(data['groups'])} module skeleton(s)",
                             payload={"groups": [g.get("id") for g in data["groups"]]})
