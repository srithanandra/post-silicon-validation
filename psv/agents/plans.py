"""Deterministic plan templates: intent category -> ordered agent pipeline.

Part 1 ships template-only planning so the workflow runs with no ANTHROPIC_API_KEY.
Parts 2/3 add the LLM customization layer (scope to a peripheral, append the
CodeFix branch on failure, etc.) on top of these safe defaults.
"""
from __future__ import annotations

# category -> ordered list of agent names (linear pipeline in Part 1)
TEMPLATES: dict[str, list[str]] = {
    "run": ["execution", "report", "memory"],
    "noop": ["noop"],
}

DEFAULT_CATEGORY = "run"


def classify(intent: str) -> str:
    """Map a natural-language intent to a template category (keyword-based)."""
    t = (intent or "").lower()
    if "noop" in t or "skeleton" in t:
        return "noop"
    # Part 1 only knows how to run the active model; everything else defaults to it.
    return DEFAULT_CATEGORY
