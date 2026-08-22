"""psv.agents — the multi-agent test workflow layer.

Part 1 (Foundation & First Working Slice) of docs/agent-workflow-plan.md:
shared contracts (base/lifecycle/llm), the SQLite run store, the Orchestrator +
registry + planner, and the first real agents (Execution/Report/Memory).

Nothing in this package imports psv.api (the API imports agents, not the other
way round) — this keeps the dependency direction one-way and avoids cycles.
"""
