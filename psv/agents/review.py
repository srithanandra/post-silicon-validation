"""Review Agent — checks the generated draft is sound.

The validation gate before a draft can be promoted. Deterministic core reuses
loader.load_model (which already enforces read-only ops via _VALID_OPS,
mandatory citations, and globally-unique ids), then adds address-in-bounds and
empty-group warnings. A load failure blocks promotion.
"""
from __future__ import annotations

import json
import re

from ..model.loader import ModelError, load_model
from ..model.schema import ModelMetadata
from .base import Agent, RunContext, StepOutput, StepRecord
from .draft import draft_path


def _hex(v: str, default: int) -> int:
    try:
        return int(str(v), 16) if str(v).lower().startswith("0x") else int(v)
    except (TypeError, ValueError):
        return default


def _size_bytes(v: str, default: int) -> int:
    m = re.match(r"\s*(\d+)\s*([kKmM]?)", str(v))
    if not m:
        return default
    n = int(m.group(1))
    return n * {"k": 1024, "m": 1024 * 1024, "": 1}[m.group(2).lower()]


def _regions(meta: ModelMetadata) -> list[tuple[int, int]]:
    fb = _hex(meta.flash_base, 0x08000000)
    fs = _size_bytes(meta.flash_size, 128 * 1024)
    sb = _hex(meta.sram_base, 0x20000000)
    ss = _size_bytes(meta.sram_size, 64 * 1024)
    return [
        (fb, fb + fs),                       # flash
        (sb, sb + ss),                       # sram
        (0x1FFFF000, 0x20000000),            # system memory / option bytes (F1)
        (0x40000000, 0x60000000),            # peripherals
        (0xE0000000, 0xE0100000),            # private peripheral bus (DBGMCU, etc.)
    ]


class ReviewAgent(Agent):
    name = "review"

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        p = draft_path(ctx)
        if not p.exists():
            return StepOutput.failed("no draft to review")

        try:
            model = load_model(p)
        except ModelError as exc:
            self._write(ctx, {"ok": False, "errors": [str(exc)], "warnings": [], "checked": 0})
            return StepOutput.failed(f"review failed: {exc}")

        warnings: list[str] = []
        regions = _regions(model.metadata)
        for c in model.all_checks():
            addr = c.access.address
            if not any(lo <= addr < hi for lo, hi in regions):
                warnings.append(f"{c.id}: address 0x{addr:X} outside known memory regions")
        for g in model.groups:
            if not g.checks:
                warnings.append(f"group '{g.id}' has no checks")

        review = {"ok": True, "errors": [], "warnings": warnings, "checked": len(model.all_checks())}
        self._write(ctx, review)
        ctx.log(f"review passed: {review['checked']} check(s), {len(warnings)} warning(s)", step.id)
        return StepOutput.ok(f"review passed: {review['checked']} check(s), {len(warnings)} warning(s)",
                             artifact_refs=[str(ctx.run_dir / "review.json")], payload=review)

    @staticmethod
    def _write(ctx: RunContext, review: dict) -> None:
        (ctx.run_dir / "review.json").write_text(json.dumps(review, indent=2), encoding="utf-8")
