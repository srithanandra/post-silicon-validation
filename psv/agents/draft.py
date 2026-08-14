"""Per-run draft model helpers.

The generation pipeline accumulates a datasheet-model draft at
run_dir/model.draft.yaml (per-run, so concurrent runs never clobber the single
global draft_model_path()). It is copied to the global draft only at the
promote gate. The file lives on disk, not the in-memory blackboard, so it
survives the approval pause/resume.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .base import RunContext


def draft_path(ctx: RunContext) -> Path:
    return ctx.run_dir / "model.draft.yaml"


def load_draft(ctx: RunContext) -> dict[str, Any]:
    p = draft_path(ctx)
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def save_draft(ctx: RunContext, data: dict[str, Any]) -> Path:
    p = draft_path(ctx)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p
