"""Load and validate a YAML datasheet model into typed schema objects.

Validation is intentionally strict and explicit: a malformed datasheet file
should fail loudly at load time with a pointer to the offending check, not
produce a silently-wrong INDETERMINATE at run time.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .schema import Access, Check, DatasheetModel, Expectation, Group, ModelMetadata

_VALID_OPS = {"read8", "read16", "read32"}


class ModelError(Exception):
    """Raised when a datasheet model file is missing required fields or malformed."""


def _require(d: dict, key: str, where: str):
    if key not in d:
        raise ModelError(f"{where}: missing required key '{key}'")
    return d[key]


def _parse_access(d: dict, where: str) -> Access:
    op = _require(d, "op", where)
    if op not in _VALID_OPS:
        raise ModelError(f"{where}: op '{op}' must be one of {sorted(_VALID_OPS)}")
    address = _require(d, "address", where)
    if not isinstance(address, int):
        raise ModelError(f"{where}: address must be an integer (use 0x... in YAML)")
    mask = d.get("mask")
    if mask is not None and not isinstance(mask, int):
        raise ModelError(f"{where}: mask must be an integer")
    return Access(op=op, address=address, shift=int(d.get("shift", 0)), mask=mask)


def _parse_expectation(d: dict, where: str) -> Expectation:
    keys = [k for k in ("equals", "one_of", "in_range") if k in d]
    if len(keys) != 1:
        raise ModelError(
            f"{where}: expect must contain exactly one of "
            f"'equals', 'one_of', 'in_range' (found {keys or 'none'})"
        )
    if "equals" in d:
        return Expectation(equals=int(d["equals"]))
    if "one_of" in d:
        vals = d["one_of"]
        if not isinstance(vals, list) or not vals:
            raise ModelError(f"{where}: one_of must be a non-empty list")
        return Expectation(one_of=tuple(int(v) for v in vals))
    rng = d["in_range"]
    if not isinstance(rng, list) or len(rng) != 2:
        raise ModelError(f"{where}: in_range must be a [min, max] list")
    return Expectation(in_range=(int(rng[0]), int(rng[1])))


def _parse_check(d: dict, group_id: str, group_peripheral: str | None) -> Check:
    cid = _require(d, "id", f"check in group '{group_id}'")
    where = f"check '{cid}'"
    feature = d.get("feature")
    feature_title = None
    feature_description = None
    if isinstance(feature, dict):
        feature_title = feature.get("title")
        feature_description = feature.get("description")
    pin = d.get("pin")
    pin_signal = pin_label = pin_mode = None
    if isinstance(pin, dict):
        pin_signal = pin.get("signal")
        pin_label = pin.get("label") or pin.get("pin")
        pin_mode = pin.get("mode")
    tags_raw = d.get("tags") or []
    tags = tuple(str(t) for t in tags_raw) if isinstance(tags_raw, list) else ()
    return Check(
        id=cid,
        name=_require(d, "name", where),
        access=_parse_access(_require(d, "access", where), f"{where}.access"),
        expect=_parse_expectation(_require(d, "expect", where), f"{where}.expect"),
        citation=_require(d, "citation", where),
        unit=d.get("unit"),
        description=d.get("description"),
        peripheral_id=d.get("peripheral_id") or group_peripheral,
        tags=tags,
        feature_title=feature_title,
        feature_description=feature_description,
        pin_signal=pin_signal,
        pin_label=pin_label,
        pin_mode=pin_mode,
    )


def _parse_metadata(raw: dict | None) -> ModelMetadata:
    if not raw:
        return ModelMetadata()
    mem = raw.get("memory") or {}
    return ModelMetadata(
        core=str(raw.get("core", "Cortex-M3")),
        max_clock=str(raw.get("max_clock", "72 MHz")),
        flash=str(raw.get("flash", "64 KB")),
        ram=str(raw.get("ram", "20 KB")),
        package=str(raw.get("package", "LQFP-48")),
        summary=str(raw.get("summary", "")),
        flash_base=str(mem.get("flash_base", "0x08000000")),
        flash_size=str(mem.get("flash_size", raw.get("flash", "64 KB"))),
        sram_base=str(mem.get("sram_base", "0x20000000")),
        sram_size=str(mem.get("sram_size", raw.get("ram", "20 KB"))),
    )


def load_model(path: str | Path) -> DatasheetModel:
    path = Path(path)
    if not path.exists():
        raise ModelError(f"datasheet model not found: {path}")

    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)

    if not isinstance(data, dict):
        raise ModelError(f"{path}: top-level YAML must be a mapping")

    target = _require(data, "target", str(path))
    groups_raw = _require(data, "groups", str(path))
    if not isinstance(groups_raw, list) or not groups_raw:
        raise ModelError(f"{path}: 'groups' must be a non-empty list")

    groups = []
    seen_check_ids: set[str] = set()
    for g in groups_raw:
        gid = _require(g, "id", "group")
        g_peripheral = g.get("peripheral_id")
        checks = []
        for c in _require(g, "checks", f"group '{gid}'"):
            check = _parse_check(c, gid, g_peripheral)
            if check.id in seen_check_ids:
                raise ModelError(f"duplicate check id '{check.id}'")
            seen_check_ids.add(check.id)
            checks.append(check)
        groups.append(
            Group(
                id=gid,
                name=_require(g, "name", f"group '{gid}'"),
                checks=tuple(checks),
                category=g.get("category"),
                peripheral_id=g.get("peripheral_id"),
                color=g.get("color"),
                bus=g.get("bus"),
                instance=g.get("instance"),
                base_address=g.get("base_address"),
                clock=g.get("clock"),
                modes=g.get("modes"),
                roles=g.get("roles"),
            )
        )

    return DatasheetModel(
        target_name=_require(target, "name", "target"),
        family=target.get("family", "unknown"),
        reference=target.get("reference", "unspecified"),
        groups=tuple(groups),
        metadata=_parse_metadata(data.get("metadata")),
    )
