"""Agent registry — name -> Agent, so the Planner can name agents and the
Orchestrator can dispatch them by string.
"""
from __future__ import annotations

from .base import Agent

_REGISTRY: dict[str, Agent] = {}


def register(agent: Agent) -> Agent:
    if agent.name in _REGISTRY:
        raise ValueError(f"agent '{agent.name}' already registered")
    _REGISTRY[agent.name] = agent
    return agent


def get_agent(name: str) -> Agent:
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f"unknown agent '{name}' (registered: {sorted(_REGISTRY)})")


def describe_all() -> list[dict]:
    return [{"name": a.name, "llm_backed": a.llm_backed} for a in _REGISTRY.values()]


def load_builtin_agents() -> None:
    """Import + register the Part-1 agents. Idempotent."""
    if _REGISTRY:
        return
    from .noop import NoOpAgent
    from .execution import ExecutionAgent
    from .report_agent import ReportAgent
    from .memory_agent import MemoryAgent

    register(NoOpAgent())
    register(ExecutionAgent())
    register(ReportAgent())
    register(MemoryAgent())
