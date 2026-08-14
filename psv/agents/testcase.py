"""TestCase Agent — writes each test case.

For each Group skeleton, writes the individual Checks (register/field to read,
expected value, and a MANDATORY citation) grounded in retrieved datasheet
context. This is the core generative step, the direct analogue of the existing
scan_documents per-check extraction. Fills checks[] in the per-run draft.
"""
from __future__ import annotations

import yaml

from .base import LLMAgent, RunContext, StepOutput, StepRecord
from .draft import load_draft, save_draft
from .llm import strip_fences

_SYSTEM = """You are the TestCase agent. For ONE peripheral of an MCU, write
post-silicon validation CHECKS grounded ONLY in the provided datasheet context.
Output ONLY valid YAML (no fences): a list of checks of the form:

- id: <group>.<unique>
  name: ...
  access:
    op: read8|read16|read32
    address: 0x........        # hex integer
    shift: 0                   # optional bitfield
    mask: 0x....               # optional bitfield
  expect:
    equals: 0x....             # OR one_of: [..]  OR in_range: [min, max]
  citation: "RM0008 §.. — ..."

Rules (load-bearing):
- ONLY read8, read16, read32. NEVER a write.
- EVERY check MUST have a citation drawn from the provided context.
- Do NOT invent addresses not supported by the context; omit uncertain checks.
- Prefer reset values, device IDs, and memory-map facts.
"""


class TestCaseAgent(LLMAgent):
    name = "testcase"
    system_prompt = _SYSTEM

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        draft = load_draft(ctx)
        groups = draft.get("groups") if isinstance(draft, dict) else None
        if not groups:
            return StepOutput.failed("no draft groups (testmodule must run first)")

        only = step.params.get("peripheral_id")
        total = 0
        touched = 0
        for g in groups:
            if only and (g.get("peripheral_id") or g.get("id")) != only:
                continue
            if g.get("checks"):  # already populated
                total += len(g["checks"])
                continue
            touched += 1
            query = f"{g.get('name', '')} {g.get('peripheral_id', g.get('id', ''))} register reset"
            context = ctx.kb.search(query).get("context", "") if ctx.kb else ""
            user = (
                f"Peripheral: {g.get('name')} (id={g.get('peripheral_id') or g.get('id')}, "
                f"base={g.get('base_address', 'n/a')}, bus={g.get('bus', 'n/a')}).\n\n"
                f"Datasheet context:\n{context or '(none available)'}\n"
            )
            try:
                raw = self.call(ctx, user, max_tokens=3072)
                checks = yaml.safe_load(strip_fences(raw))
            except RuntimeError as exc:
                return StepOutput.failed(f"LLM error on group '{g.get('id')}': {exc}")
            except yaml.YAMLError as exc:
                return StepOutput.failed(f"could not parse checks for '{g.get('id')}': {exc}")

            if checks is None:
                checks = []
            if not isinstance(checks, list):
                return StepOutput.failed(f"checks for '{g.get('id')}' must be a YAML list")
            g["checks"] = checks
            total += len(checks)

        save_draft(ctx, draft)
        ctx.log(f"wrote {total} check(s) across {touched} group(s)", step.id)
        return StepOutput.ok(f"{total} check(s) written", payload={"checks": total, "groups": touched})
