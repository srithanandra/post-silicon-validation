"""Execution Agent — runs the tests for real.

A thin orchestrator around the existing engine. It builds a transport the same
way the /api/validate path does (mock vs pyOCD, probe-guarded), runs
engine.run, and puts the RunResult on the blackboard for the Report/Memory
agents. It writes no new run loop and is read-only against hardware by
construction (PyocdTransport exposes no writes).

FAIL / INDETERMINATE are NORMAL terminal outcomes (the clone bench chip
legitimately yields 2 FAIL / 1 PASS) — the STEP still SUCCEEDS. Only a
transport/connection failure fails the step.
"""
from __future__ import annotations

from ..config import probe_uid, target_override
from ..engine.runner import run as engine_run
from ..transport.base import TransportError
from .base import Agent, RunContext, StepOutput, StepRecord


def _build_transport(mock: bool, model):
    if mock:
        from ..mock_memory import build_mock_memory
        from ..transport.mock_transport import MockTransport
        return MockTransport(build_mock_memory(model)), "mock"
    from ..transport.pyocd_transport import PyocdTransport
    return PyocdTransport(target_override=target_override(), unique_id=probe_uid()), "ST-Link (pyOCD)"


class ExecutionAgent(Agent):
    name = "execution"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        model = ctx.load_active_model()
        mock = bool(step.params.get("mock", ctx.options.get("mock", False)))
        peripheral_id = step.params.get("peripheral_id") or ctx.options.get("peripheral_id")
        group_ids = step.params.get("groups") or ctx.options.get("groups")

        if peripheral_id:
            groups = model.select_by_peripheral(peripheral_id)
        elif group_ids:
            groups = model.select(group_ids)
        else:
            groups = list(model.groups)

        if not groups:
            return StepOutput.failed(f"no matching checks (peripheral={peripheral_id}, groups={group_ids})")

        if not mock:
            from ..device import get_device_status
            dev = get_device_status()
            if not dev.probe_found:
                return StepOutput.failed("no debug probe found; connect ST-Link or run with mock=true")

        transport, probe_label = _build_transport(mock, model)
        ctx.log(f"executing {sum(len(g.checks) for g in groups)} checks via {probe_label}", step.id)
        try:
            with transport:
                result = engine_run(transport, model, groups=groups)
        except TransportError as exc:
            return StepOutput.failed(f"transport error: {exc}")

        counts = result.counts
        ctx.blackboard["run_result"] = result
        ctx.blackboard["probe_label"] = probe_label
        summary = (f"{len(result.results)} checks — {counts['PASS']} pass, "
                   f"{counts['FAIL']} fail, {counts['INDETERMINATE']} indeterminate")
        return StepOutput.ok(summary, payload={"counts": counts, "probe": probe_label,
                                               "overall": "PASS" if result.passed else "FAIL"})
