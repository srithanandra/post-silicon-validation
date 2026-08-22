"""Shared agent contracts — the single seam all 14 agents compose through.

Frozen in Part 1 so Parts 2/3 extend rather than redefine:
  - Agent.run(ctx: RunContext, step: StepRecord) -> StepOutput
  - RunContext carries run_id, the RunStore, a progress emitter, the llm_call
    primitive, model accessors, a per-run scratch dir, an in-process blackboard
    for rich inter-step hand-off, and a KnowledgeBase handle (None until Part 2).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from ..model.schema import DatasheetModel
from .lifecycle import EventKind, StepStatus

if TYPE_CHECKING:  # avoid import cycle at runtime; store imports nothing from here
    from .store import RunStore


@dataclass
class StepRecord:
    """In-memory view of a `steps` row, handed to an agent's run()."""

    id: str
    run_id: str
    seq: int
    agent_name: str
    params: dict[str, Any] = field(default_factory=dict)
    depends_on: list[str] = field(default_factory=list)
    needs_approval: bool = False


@dataclass
class StepOutput:
    """An agent's return value — the stable hand-off to the Orchestrator."""

    status: StepStatus
    summary: str = ""
    artifact_refs: list[str] = field(default_factory=list)  # file paths, not blobs
    needs_approval: bool = False
    error: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def ok(cls, summary: str, **kw) -> "StepOutput":
        return cls(status=StepStatus.SUCCEEDED, summary=summary, **kw)

    @classmethod
    def failed(cls, error: str, **kw) -> "StepOutput":
        return cls(status=StepStatus.FAILED, error=error, summary=error, **kw)


@dataclass
class RunContext:
    run_id: str
    project_id: str
    store: "RunStore"
    run_dir: Path
    options: dict[str, Any] = field(default_factory=dict)
    blackboard: dict[str, Any] = field(default_factory=dict)
    llm: Callable[..., str] | None = None
    kb: Any | None = None  # KnowledgeBase handle, wired in Part 2

    def emit(self, kind: EventKind, payload: dict[str, Any], step_id: str | None = None) -> None:
        self.store.append_event(self.run_id, step_id, kind.value, payload)

    def log(self, message: str, step_id: str | None = None) -> None:
        self.emit(EventKind.LOG, {"message": message}, step_id)

    def load_active_model(self) -> DatasheetModel:
        from ..project import load_active_model
        return load_active_model()


class Agent(ABC):
    """Every worker agent subclasses this. `name` is its registry key."""

    name: str = "agent"
    llm_backed: bool = False

    @abstractmethod
    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        ...


class LLMAgent(Agent):
    """Base for Claude-backed agents (Parts 2/3). Centralizes the llm_call hop."""

    llm_backed = True
    system_prompt: str = ""

    def call(self, ctx: RunContext, user: str, *, max_tokens: int = 4096,
             model: str | None = None) -> str:
        if ctx.llm is None:
            raise RuntimeError("no llm_call bound on this RunContext")
        return ctx.llm(self.system_prompt, user, max_tokens=max_tokens, model=model)
