"""Planner — works out which agents to run and in what order.

Part 1: deterministic template planner. Given an intent + options it emits a
typed Plan (ordered StepSpecs, linear depends_on). run_id is allocated here so
there is a single owner of run identity. The LLM customization path is a
Part-2/3 addition layered on top; classify() already isolates the seam.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from . import plans


@dataclass
class StepSpec:
    seq: int
    agent_name: str
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    needs_approval: bool = False
    id: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = uuid.uuid4().hex


@dataclass
class Plan:
    run_id: str
    intent: str
    category: str
    steps: list[StepSpec]

    def to_json(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "intent": self.intent,
            "category": self.category,
            "steps": [
                {"seq": s.seq, "id": s.id, "agent_name": s.agent_name,
                 "params": s.params, "depends_on": s.depends_on,
                 "needs_approval": s.needs_approval}
                for s in self.steps
            ],
        }


def _params_for(agent_name: str, intent: str, options: dict[str, Any]) -> dict[str, Any]:
    peripheral_id = options.get("peripheral_id")
    if agent_name == "execution":
        return {"mock": bool(options.get("mock", False)),
                "peripheral_id": peripheral_id, "groups": options.get("groups")}
    if agent_name == "knowledge":
        return {"query": peripheral_id or intent}
    if agent_name == "testplan":
        return {"intent": intent, "peripheral_id": peripheral_id}
    if agent_name == "testcase":
        return {"peripheral_id": peripheral_id}
    if agent_name == "codefix_propose":
        extra = {}
        if options.get("proposed_yaml"):
            extra["proposed_yaml"] = options["proposed_yaml"]
            extra["rationale"] = options.get("rationale", "planner-supplied draft")
        return extra
    if agent_name == "curator" and options.get("lesson"):
        return {"lesson": options["lesson"]}
    return {}


def build_plan(intent: str, options: dict[str, Any] | None = None,
               run_id: str | None = None) -> Plan:
    options = options or {}
    run_id = run_id or uuid.uuid4().hex
    category = plans.classify(intent)
    agent_names = plans.TEMPLATES[category]

    steps: list[StepSpec] = []
    prev_id: str | None = None
    for i, agent_name in enumerate(agent_names):
        spec = StepSpec(
            seq=i,
            agent_name=agent_name,
            params=_params_for(agent_name, intent, options),
            depends_on=[prev_id] if prev_id else [],
            needs_approval=agent_name in plans.NEEDS_APPROVAL,
        )
        steps.append(spec)
        prev_id = spec.id
    return Plan(run_id=run_id, intent=intent, category=category, steps=steps)
