"""The check engine: evaluate datasheet checks against a live target.

Depends only on the abstract Transport and the typed datasheet model, so it is
agnostic to both the probe (pyOCD/OpenOCD/mock) and the specific MCU.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ..model.schema import Check, DatasheetModel, Group
from ..transport.base import Transport, TransportError


class Status(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INDETERMINATE = "INDETERMINATE"


@dataclass
class CheckResult:
    check_id: str
    name: str
    group_id: str
    status: Status
    expected: str
    actual: int | None
    raw: int | None
    citation: str
    unit: str | None = None
    detail: str | None = None

    def actual_str(self) -> str:
        if self.actual is None:
            return "—"
        s = f"0x{self.actual:X} ({self.actual})"
        return f"{s} {self.unit}" if self.unit else s


@dataclass
class RunResult:
    target_name: str
    family: str
    reference: str
    results: list[CheckResult] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        c = {s.value: 0 for s in Status}
        for r in self.results:
            c[r.status.value] += 1
        return c

    @property
    def passed(self) -> bool:
        """True only if there are zero FAIL and zero INDETERMINATE results."""
        return all(r.status is Status.PASS for r in self.results)


def evaluate_check(transport: Transport, check: Check) -> CheckResult:
    a = check.access
    common = dict(
        check_id=check.id,
        name=check.name,
        group_id="",  # filled by caller
        expected=check.expect.describe(),
        citation=check.citation,
        unit=check.unit,
    )
    try:
        raw = transport.read(a.op, a.address)
    except TransportError as exc:
        return CheckResult(status=Status.INDETERMINATE, actual=None, raw=None,
                           detail=f"read failed: {exc}", **common)

    value = a.extract(raw)
    ok = check.expect.matches(value)
    return CheckResult(
        status=Status.PASS if ok else Status.FAIL,
        actual=value,
        raw=raw,
        detail=None if ok else f"expected {check.expect.describe()}, got 0x{value:X}",
        **common,
    )


def run(transport: Transport, model: DatasheetModel,
        groups: list[Group] | None = None) -> RunResult:
    """Run all checks (or a selected subset of groups) against the target."""
    selected = groups if groups is not None else list(model.groups)
    run_result = RunResult(model.target_name, model.family, model.reference)
    for group in selected:
        for check in group.checks:
            result = evaluate_check(transport, check)
            result.group_id = group.id
            run_result.results.append(result)
    return run_result
