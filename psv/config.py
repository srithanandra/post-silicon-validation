"""Environment-backed configuration for PSV."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader (no dependency): KEY=VALUE lines, '#' comments.

    Only sets vars that are not already present in the real environment, so an
    explicit export always wins. Called once at import so agents can read
    ANTHROPIC_API_KEY / PSV_* from the .env the user maintains.
    """
    env_path = path or (ROOT / ".env")
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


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


def db_path() -> Path:
    """SQLite DB holding ONLY agent-run orchestration state (runs/steps/events).

    Domain artifacts (models, reports, lessons) stay as files; see the agent
    workflow plan's persistence boundary. Defaults per-project; PSV_DB_PATH
    overrides (resolved relative to the repo root if not absolute)."""
    override = os.environ.get("PSV_DB_PATH", "").strip()
    if override:
        p = Path(override)
        return p if p.is_absolute() else ROOT / p
    return project_dir() / "database.db"


def knowledge_dir() -> Path:
    return project_dir() / "knowledge"


def memory_dir() -> Path:
    return knowledge_dir() / "memory"


def lessons_dir() -> Path:
    return knowledge_dir() / "lessons"


def index_path() -> Path:
    return knowledge_dir() / "index.json"


def runs_dir() -> Path:
    return project_dir() / "runs"


def proposals_dir() -> Path:
    return project_dir() / "proposals"


def chat_dir() -> Path:
    return knowledge_dir() / "chat"


def firmware_writes_enabled() -> bool:
    return os.environ.get("PSV_FIRMWARE_WRITES", "").strip().lower() in {"1", "true", "yes"}


def psv_source_fixes_enabled() -> bool:
    return os.environ.get("PSV_SOURCE_FIXES", "").strip().lower() in {"1", "true", "yes"}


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


# Load .env once on import so ANTHROPIC_API_KEY / PSV_* set there take effect.
load_dotenv()
