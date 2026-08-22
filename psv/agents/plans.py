"""Deterministic plan templates: intent category -> ordered agent pipeline.

Part 1 ships template-only planning so the workflow runs with no ANTHROPIC_API_KEY.
Parts 2/3 add the LLM customization layer (scope to a peripheral, append the
CodeFix branch on failure, etc.) on top of these safe defaults.
"""
from __future__ import annotations

# category -> ordered list of agent names (linear pipeline)
TEMPLATES: dict[str, list[str]] = {
    "run": ["execution", "report", "memory"],
    "generate": ["knowledge", "testplan", "testmodule", "testcase", "script", "review", "promote"],
    "fix": ["codefix_propose", "codefix_apply", "curator"],
    "noop": ["noop"],
}

# Steps that pause for explicit human approval before executing.
# needs_approval is server-enforced here — never trusted from LLM output.
NEEDS_APPROVAL: set[str] = {"promote", "codefix_apply"}

DEFAULT_CATEGORY = "run"

_GENERATE_HINTS = ("generate", "write test", "create test", "author test",
                   "new test", "add test", "plan test", "scan doc")
_FIX_HINTS = ("fix", "repair", "codefix", "failure", "failed check")


def classify(intent: str) -> str:
    """Map a natural-language intent to a template category (keyword-based)."""
    t = (intent or "").lower()
    if "noop" in t or "skeleton" in t:
        return "noop"
    if any(h in t for h in _FIX_HINTS):
        return "fix"
    if any(h in t for h in _GENERATE_HINTS):
        return "generate"
    # Otherwise: run the active model.
    return DEFAULT_CATEGORY
