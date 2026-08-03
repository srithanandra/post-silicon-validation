"""Build API/UI views from a loaded DatasheetModel."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .config import report_dir
from .model.schema import Check, DatasheetModel, Group


def _hex_addr(addr: int) -> str:
    return f"0x{addr:08X}"


def build_peripheral_categories(model: DatasheetModel) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for group in model.groups:
        cat = group.category or "Other"
        if cat not in buckets:
            buckets[cat] = {"category": cat, "color": group.color or "blue", "items": []}
        elif group.color and buckets[cat]["color"] == "blue":
            buckets[cat]["color"] = group.color
        pid = group.peripheral_id or group.id
        buckets[cat]["items"].append({
            "id": pid,
            "name": group.name,
            "bus": group.bus or "—",
            "check_count": len(group.checks),
            "group_id": group.id,
        })
    order = ["Memory Interfaces", "System", "Communication", "Analog", "Timers", "Other"]
    cats = sorted(buckets.values(), key=lambda c: order.index(c["category"]) if c["category"] in order else 99)
    return cats


def checks_for_peripheral(model: DatasheetModel, peripheral_id: str) -> list[tuple[Group, Check]]:
    out: list[tuple[Group, Check]] = []
    for group in model.groups:
        if (group.peripheral_id or group.id) == peripheral_id:
            for check in group.checks:
                out.append((group, check))
        else:
            for check in group.checks:
                if check.peripheral_id == peripheral_id:
                    out.append((group, check))
    return out


def identified_peripherals(model: DatasheetModel) -> list[dict[str, str]]:
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    for group in model.groups:
        pid = group.peripheral_id or group.id
        if pid in seen:
            continue
        seen.add(pid)
        base = "—"
        if group.checks:
            base = _hex_addr(group.checks[0].access.address)
        items.append({
            "name": group.name,
            "description": group.name,
            "base": base,
        })
    return items


def register_map(model: DatasheetModel) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for check in model.all_checks():
        rows.append({
            "name": check.name,
            "description": check.description or check.citation,
            "address": _hex_addr(check.access.address),
        })
    return rows


def feature_cards(model: DatasheetModel, peripheral_id: str) -> list[dict[str, str]]:
    features: list[dict[str, str]] = []
    for _g, check in checks_for_peripheral(model, peripheral_id):
        if check.feature_title:
            features.append({
                "title": check.feature_title,
                "description": check.feature_description or check.description or "",
            })
    return features


def pin_configs(model: DatasheetModel, peripheral_id: str) -> list[dict[str, str]]:
    pins: list[dict[str, str]] = []
    seen: set[str] = set()
    for _g, check in checks_for_peripheral(model, peripheral_id):
        if not check.pin_signal or check.pin_signal in seen:
            continue
        seen.add(check.pin_signal)
        pins.append({
            "signal": check.pin_signal,
            "pin": check.pin_label or "—",
            "mode": check.pin_mode or "—",
        })
    return pins


def group_ids_for_peripheral(model: DatasheetModel, peripheral_id: str) -> list[str]:
    ids: set[str] = set()
    for group in model.groups:
        if (group.peripheral_id or group.id) == peripheral_id:
            ids.add(group.id)
        elif any(c.peripheral_id == peripheral_id for c in group.checks):
            ids.add(group.id)
    return list(ids)


def latest_report() -> dict | None:
    rdir = report_dir()
    if not rdir.exists():
        return None
    for path in sorted(rdir.glob("*.json"), reverse=True):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
    return None


def coverage_for_checks(check_ids: set[str], report: dict | None) -> list[dict[str, Any]]:
    if not report:
        return []
    by_id = {r["check_id"]: r for r in report.get("results", [])}
    items: list[dict[str, Any]] = []
    for cid in sorted(check_ids):
        row = by_id.get(cid)
        if row is None:
            items.append({"label": cid, "percent": 0, "status": "NOT_RUN"})
        elif row["status"] == "PASS":
            items.append({"label": row.get("name", cid), "percent": 100, "status": "PASS"})
        elif row["status"] == "FAIL":
            items.append({"label": row.get("name", cid), "percent": 100, "status": "FAIL"})
        else:
            items.append({"label": row.get("name", cid), "percent": 50, "status": "INDETERMINATE"})
    return items


def stats_for_checks(check_ids: set[str], total_defined: int, report: dict | None) -> dict[str, Any]:
    if not report:
        return {
            "has_report": False,
            "total": total_defined,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "not_run": total_defined,
            "coverage": 0,
            "success_rate": 0,
            "overall": None,
        }
    results = [r for r in report.get("results", []) if r["check_id"] in check_ids]
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    indet = sum(1 for r in results if r["status"] == "INDETERMINATE")
    run_count = len(results)
    not_run = max(0, total_defined - run_count)
    coverage = round((run_count / total_defined) * 100) if total_defined else 0
    success = round((passed / run_count) * 100) if run_count else 0
    overall = "PASS" if run_count and failed == 0 and indet == 0 else ("FAIL" if failed or indet else None)
    if run_count and (failed or indet):
        overall = "FAIL"
    elif run_count and not failed and not indet:
        overall = "PASS"
    return {
        "has_report": True,
        "total": total_defined,
        "passed": passed,
        "failed": failed,
        "skipped": 0,
        "not_run": not_run,
        "indeterminate": indet,
        "coverage": coverage,
        "success_rate": success,
        "overall": overall,
        "results": results,
    }
