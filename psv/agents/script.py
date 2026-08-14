"""Script Agent — turns cases into runnable, verified form.

In PSV a Check is already executable via its declarative Access + Expectation, so
this agent's Part-2 job is to prove each generated Check is self-consistent and
runnable: it loads the draft, builds a mock target from the checks' own
expectations, and dry-runs the engine. A check that fails its own mock (broken
shift/mask math, colliding addresses, malformed access) is flagged before the
draft can reach Review/promote.

Deterministic — no LLM. The optional LLM address-completion and the Python
escape-hatch (test_scripts/) are deferred; if ever added, generated Python is
gated behind explicit human approval (never auto-executed).
"""
from __future__ import annotations

from ..engine.runner import Status, run as engine_run
from ..mock_memory import build_mock_memory
from ..model.loader import ModelError, load_model
from ..transport.mock_transport import MockTransport
from .base import Agent, RunContext, StepOutput, StepRecord
from .draft import draft_path


class ScriptAgent(Agent):
    name = "script"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        p = draft_path(ctx)
        if not p.exists():
            return StepOutput.failed("no draft to script (testcase must run first)")
        try:
            model = load_model(p)
        except ModelError as exc:
            return StepOutput.failed(f"draft not loadable: {exc}")
        if not model.all_checks():
            return StepOutput.failed("draft has no checks to script")

        with MockTransport(build_mock_memory(model)) as transport:
            result = engine_run(transport, model)
        bad = [r for r in result.results if r.status is not Status.PASS]
        if bad:
            details = "; ".join(f"{r.check_id}={r.status.value}" for r in bad[:5])
            return StepOutput.failed(
                f"{len(bad)}/{len(result.results)} check(s) not self-consistent on dry-run: {details}")

        ctx.log(f"dry-ran {len(result.results)} check(s); all self-consistent", step.id)
        return StepOutput.ok(f"{len(result.results)} check(s) verified runnable",
                             payload={"dry_run_checks": len(result.results)})
