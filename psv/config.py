"""Environment-backed configuration for PSV."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def project_id() -> str:
    return os.environ.get("PSV_PROJECT_ID", "postsiliconf1")


def project_dir() -> Path:
    return ROOT / "projects" / project_id()


def active_model_path() -> Path:
    return project_dir() / "model.yaml"


def draft_model_path() -> Path:
    return project_dir() / "model.draft.yaml"


def documents_dir() -> Path:
    return project_dir() / "documents"


def report_dir() -> Path:
    return Path(os.environ.get("PSV_REPORT_DIR", str(ROOT / "reports")))


def probe_uid() -> str | None:
    uid = os.environ.get("PSV_PROBE_UID", "").strip()
    return uid or None


def target_override() -> str:
    return os.environ.get("PSV_TARGET_OVERRIDE", "cortex_m")


def anthropic_api_key() -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    return key or None


def claude_model() -> str:
    return os.environ.get("PSV_CLAUDE_MODEL", "claude-sonnet-4-20250514")
