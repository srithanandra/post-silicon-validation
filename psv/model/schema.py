"""Structured representation of datasheet-derived facts.

These dataclasses mirror the YAML datasheet model 1:1. Keeping the schema
explicit (rather than passing raw dicts around) means the loader validates
shape once, and the engine works against typed objects.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Access:
    """How to obtain a value from the target: read a width at an address, then
    extract an optional bitfield via (value >> shift) & mask."""

    op: str  # "read8" | "read16" | "read32"
    address: int
    shift: int = 0
    mask: int | None = None  # applied after shift; None means "no masking"

    def extract(self, raw: int) -> int:
        v = raw >> self.shift
        if self.mask is not None:
            v &= self.mask
        return v


@dataclass(frozen=True)
class Expectation:
    """Exactly one of these is set, determining how the extracted value is judged."""

    equals: int | None = None
    one_of: tuple[int, ...] | None = None
    in_range: tuple[int, int] | None = None  # inclusive (min, max)

    def describe(self) -> str:
        if self.equals is not None:
            return f"== 0x{self.equals:X} ({self.equals})"
        if self.one_of is not None:
            return "one of {" + ", ".join(f"0x{v:X}" for v in self.one_of) + "}"
        if self.in_range is not None:
            lo, hi = self.in_range
            return f"in [{lo}, {hi}]"
        return "<no expectation>"

    def matches(self, value: int) -> bool:
        if self.equals is not None:
            return value == self.equals
        if self.one_of is not None:
            return value in self.one_of
        if self.in_range is not None:
            lo, hi = self.in_range
            return lo <= value <= hi
        return False


@dataclass(frozen=True)
class Check:
    id: str
    name: str
    access: Access
    expect: Expectation
    citation: str
    unit: str | None = None
    description: str | None = None
    peripheral_id: str | None = None
    tags: tuple[str, ...] = ()
    feature_title: str | None = None
    feature_description: str | None = None
    pin_signal: str | None = None
    pin_label: str | None = None
    pin_mode: str | None = None


@dataclass(frozen=True)
class Group:
    id: str
    name: str
    checks: tuple[Check, ...]
    category: str | None = None
    peripheral_id: str | None = None
    color: str | None = None
    bus: str | None = None
    instance: str | None = None
    base_address: str | None = None
    clock: str | None = None
    modes: str | None = None
    roles: str | None = None


@dataclass(frozen=True)
class ModelMetadata:
    core: str = "Cortex-M3"
    max_clock: str = "72 MHz"
    flash: str = "64 KB"
    ram: str = "20 KB"
    package: str = "LQFP-48"
    summary: str = ""
    flash_base: str = "0x08000000"
    flash_size: str = "64 KB"
    sram_base: str = "0x20000000"
    sram_size: str = "20 KB"


@dataclass(frozen=True)
class DatasheetModel:
    target_name: str
    family: str
    reference: str
    groups: tuple[Group, ...]
    metadata: ModelMetadata = ModelMetadata()

    def all_checks(self) -> list[Check]:
        return [c for g in self.groups for c in g.checks]

    def select(self, group_ids: list[str] | None) -> list[Group]:
        if not group_ids:
            return list(self.groups)
        wanted = set(group_ids)
        return [g for g in self.groups if g.id in wanted]

    def select_by_peripheral(self, peripheral_id: str) -> list[Group]:
        selected: list[Group] = []
        for group in self.groups:
            if (group.peripheral_id or group.id) == peripheral_id:
                selected.append(group)
            elif any(c.peripheral_id == peripheral_id for c in group.checks):
                selected.append(group)
        return selected
