"""Run/step state machine: status enums and the legal transitions.

The Orchestrator enforces these transitions; the UI mirrors them. Keeping the
allowed-transition tables explicit means an illegal transition is a caught bug,
not a silently corrupt run.
"""
from __future__ import annotations

from enum import Enum


class RunStatus(str, Enum):
    PENDING = "PENDING"
    PLANNING = "PLANNING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    DONE = "DONE"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class StepStatus(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    ROLLED_BACK = "ROLLED_BACK"


class EventKind(str, Enum):
    STATUS_CHANGE = "status_change"
    LOG = "log"
    ARTIFACT = "artifact"
    APPROVAL_REQUEST = "approval_request"
    ERROR = "error"
    DONE = "done"


RUN_TERMINAL = {RunStatus.DONE, RunStatus.FAILED, RunStatus.CANCELLED}
STEP_TERMINAL = {StepStatus.SUCCEEDED, StepStatus.FAILED, StepStatus.SKIPPED, StepStatus.ROLLED_BACK}

_RUN_TRANSITIONS: dict[RunStatus, set[RunStatus]] = {
    RunStatus.PENDING: {RunStatus.PLANNING, RunStatus.RUNNING, RunStatus.FAILED, RunStatus.CANCELLED},
    RunStatus.PLANNING: {RunStatus.RUNNING, RunStatus.FAILED, RunStatus.CANCELLED},
    RunStatus.RUNNING: {RunStatus.WAITING_APPROVAL, RunStatus.DONE, RunStatus.FAILED, RunStatus.CANCELLED},
    RunStatus.WAITING_APPROVAL: {RunStatus.RUNNING, RunStatus.FAILED, RunStatus.CANCELLED},
    RunStatus.DONE: set(),
    RunStatus.FAILED: set(),
    RunStatus.CANCELLED: set(),
}


def can_transition(current: RunStatus, target: RunStatus) -> bool:
    return target in _RUN_TRANSITIONS.get(current, set())
