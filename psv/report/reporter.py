"""Render a RunResult to JSON (machine-readable) and Markdown (human-readable).

Every report is timestamped and records the datasheet/reference revision the
checks were derived from (PRD FR4.4), and every row carries its citation
(PRD NFR2 traceability).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..engine.runner import RunResult, Status

_STATUS_ICON = {"PASS": "✅", "FAIL": "❌", "INDETERMINATE": "⚠️"}


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_dict(run: RunResult, timestamp: str, probe: str | None) -> dict:
    return {
        "schema": "psv.report/v1",
        "generated_utc": timestamp,
        "probe": probe,
        "target": {
            "name": run.target_name,
            "family": run.family,
            "reference": run.reference,
        },
        "summary": {
            "total": len(run.results),
            **run.counts,
            "overall": "PASS" if run.passed else "FAIL",
        },
        "results": [
            {
                "check_id": r.check_id,
                "name": r.name,
                "group": r.group_id,
                "status": r.status.value,
                "expected": r.expected,
                "actual": r.actual,
                "actual_hex": None if r.actual is None else f"0x{r.actual:X}",
                "raw": r.raw,
                "raw_hex": None if r.raw is None else f"0x{r.raw:X}",
                "unit": r.unit,
                "citation": r.citation,
                "detail": r.detail,
            }
            for r in run.results
        ],
    }


def write_json(run: RunResult, path: str | Path, *, timestamp: str | None = None,
               probe: str | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = to_dict(run, timestamp or _timestamp(), probe)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def render_markdown(run: RunResult, *, timestamp: str | None = None,
                    probe: str | None = None) -> str:
    ts = timestamp or _timestamp()
    c = run.counts
    overall = "PASS" if run.passed else "FAIL"
    lines = [
        f"# Post-Silicon Validation Report — {run.target_name}",
        "",
        f"- **Overall:** {_STATUS_ICON.get(overall, '')} **{overall}**",
        f"- **Generated (UTC):** {ts}",
        f"- **Probe:** {probe or 'n/a'}",
        f"- **Family:** {run.family}",
        f"- **Reference:** {run.reference}",
        f"- **Totals:** {len(run.results)} checks — "
        f"{c['PASS']} pass, {c['FAIL']} fail, {c['INDETERMINATE']} indeterminate",
        "",
        "| Status | Check | Expected | Actual | Citation |",
        "|---|---|---|---|---|",
    ]
    for r in run.results:
        icon = _STATUS_ICON.get(r.status.value, "")
        detail = f"<br>_{r.detail}_" if r.detail else ""
        lines.append(
            f"| {icon} {r.status.value} | {r.name}{detail} | {r.expected} | "
            f"{r.actual_str()} | {r.citation} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_markdown(run: RunResult, path: str | Path, *, timestamp: str | None = None,
                   probe: str | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(run, timestamp=timestamp, probe=probe), encoding="utf-8")
    return path
