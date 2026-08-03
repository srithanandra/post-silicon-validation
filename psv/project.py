"""Project workspace: ensure dirs exist and load the active datasheet model."""
from __future__ import annotations

import shutil
from pathlib import Path

from .config import (
    active_model_path,
    documents_dir,
    draft_model_path,
    project_dir,
    project_id,
)
from .model.loader import ModelError, load_model
from .model.schema import DatasheetModel

_SEED = Path(__file__).resolve().parent.parent / "datasheets" / "stm32f103c8t6.yaml"


def ensure_project() -> Path:
    root = project_dir()
    root.mkdir(parents=True, exist_ok=True)
    documents_dir().mkdir(parents=True, exist_ok=True)
    active = active_model_path()
    if not active.exists():
        if _SEED.exists():
            shutil.copy(_SEED, active)
        else:
            raise ModelError(f"no seed model and missing {active}")
    return root


def load_active_model() -> DatasheetModel:
    ensure_project()
    return load_model(active_model_path())


def load_draft_model() -> DatasheetModel | None:
    path = draft_model_path()
    if not path.exists():
        return None
    return load_model(path)
