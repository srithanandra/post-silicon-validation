"""Build in-memory mock target map from model expectations (mock transport only)."""
from __future__ import annotations

from collections import defaultdict

from .model.schema import Check, DatasheetModel


def build_mock_memory(model: DatasheetModel) -> dict[int, int]:
    by_addr: dict[int, list[Check]] = defaultdict(list)
    for check in model.all_checks():
        by_addr[check.access.address].append(check)

    memory: dict[int, int] = {}
    for addr, checks in by_addr.items():
        raw = 0
        for check in checks:
            val = _pick_value(check)
            shift = check.access.shift
            mask = check.access.mask
            if shift:
                raw |= (val & (mask or 0xFFFFFFFF)) << shift
            elif mask is not None:
                raw = (raw & ~mask) | (val & mask)
            else:
                raw = val
        memory[addr] = raw
    return memory


def _pick_value(check: Check) -> int:
    if check.expect.equals is not None:
        return check.expect.equals
    if check.expect.one_of:
        return check.expect.one_of[0]
    if check.expect.in_range:
        return check.expect.in_range[0]
    return 0
