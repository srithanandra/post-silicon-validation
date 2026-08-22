"""Chat Agent — conversational front door. Never mutates.

Classifies intent and returns a confirmable action. Side-effectful intents
always set needs_confirmation (server-enforced, never trusted from the LLM).
Confirmed intents are dispatched by the frontend / Planner to Part 1 run endpoints.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import chat_dir
from .knowledge_base import KnowledgeBase

_SIDE_EFFECTS = {"run", "generate", "fix"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def session_path(session_id: str) -> Path:
    return chat_dir() / f"{session_id}.json"


def load_session(session_id: str) -> dict[str, Any] | None:
    p = session_path(session_id)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def save_session(session: dict[str, Any]) -> None:
    chat_dir().mkdir(parents=True, exist_ok=True)
    session_path(session["id"]).write_text(json.dumps(session, indent=2), encoding="utf-8")


def classify_chat(message: str) -> str:
    """Map a user utterance to an intent. Deterministic; LLM never overrides this."""
    t = (message or "").lower()
    if any(w in t for w in ("fix", "repair", "failure", "failed check", "codefix")):
        return "fix"
    if any(h in t for h in ("generate", "write test", "create test", "author test",
                            "new test", "add test", "plan test", "scan doc")):
        return "generate"
    if any(w in t for w in ("run validation", "run the", "validate", "execute tests",
                            "kick off", "start a run", "please run")):
        return "run"
    return "question"


def _args_for(intent: str, message: str) -> dict[str, Any]:
    args: dict[str, Any] = {"intent": message, "mock": True}
    t = message.lower()
    for token in ("identification", "flash", "rcc", "gpio", "i2c"):
        if token in t:
            args["peripheral_id"] = token
            break
    if intent == "run":
        args["intent"] = "run the active model"
    elif intent == "generate":
        args["intent"] = message
    elif intent == "fix":
        args["intent"] = "fix failing checks"
    return args


def _reply_for(intent: str, message: str, args: dict[str, Any]) -> str:
    if intent == "run":
        return ("I can start a validation run of the active model"
                + (f" for {args['peripheral_id']}" if args.get("peripheral_id") else "")
                + ". Confirm to kick it off (mock transport unless you uncheck mock).")
    if intent == "generate":
        return "I can generate new datasheet checks through the TestPlan pipeline. Confirm to start — promotion still needs a separate approval."
    if intent == "fix":
        return "I can propose an inert CodeFix for the last failing run. Confirm to start; apply still requires an approval gate and will auto-rollback on regression."
    kb = KnowledgeBase()
    hit = kb.search(message, k=3)
    if not hit["results"]:
        return "I don't have a matching datasheet or lesson snippet yet. Upload documents or approve a lesson, then ask again."
    bits = [f"- {r['source']}: {r['text'][:240].strip()}" for r in hit["results"][:3]]
    return "Here's what I found in the knowledge base:\n" + "\n".join(bits)


def chat_turn(message: str, session_id: str | None = None) -> dict[str, Any]:
    sid = session_id or uuid.uuid4().hex
    session = load_session(sid) or {"id": sid, "created_utc": _now(), "messages": []}
    session["messages"].append({"role": "user", "content": message, "ts": _now()})

    intent = classify_chat(message)
    needs = intent in _SIDE_EFFECTS  # server-enforced
    args = _args_for(intent, message) if needs else {}
    reply = _reply_for(intent, message, args)

    assistant = {
        "role": "assistant",
        "content": reply,
        "intent": intent,
        "args": args,
        "needs_confirmation": needs,
        "ts": _now(),
    }
    session["messages"].append(assistant)
    session["updated_utc"] = _now()
    save_session(session)
    return {
        "session_id": sid,
        "reply": reply,
        "intent": intent,
        "args": args,
        "needs_confirmation": needs,
        "messages": session["messages"],
    }
