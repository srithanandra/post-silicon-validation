"""Orchestrate document scan → draft YAML model."""
from __future__ import annotations

from pathlib import Path

import yaml

from ..config import active_model_path, draft_model_path
from ..model.loader import ModelError, load_model
from .claude import call_claude_for_yaml
from .pdf_text import extract_text


def scan_documents(paths: list[Path]) -> tuple[str, dict]:
    if not paths:
        raise ValueError("no documents selected for scan")

    chunks: list[str] = []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
        chunks.append(f"--- FILE: {path.name} ---\n{extract_text(path)}")

    existing = None
    active = active_model_path()
    if active.exists():
        existing = active.read_text(encoding="utf-8")

    yaml_text = call_claude_for_yaml("\n\n".join(chunks), existing)
    draft_model_path().write_text(yaml_text, encoding="utf-8")

    try:
        model = load_model(draft_model_path())
    except ModelError as exc:
        raise ModelError(f"draft model invalid: {exc}") from exc

    preview = yaml.safe_load(yaml_text)
    summary = {
        "groups": len(model.groups),
        "checks": len(model.all_checks()),
        "target": model.target_name,
    }
    return yaml_text, summary
