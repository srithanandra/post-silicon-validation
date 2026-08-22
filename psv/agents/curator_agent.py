"""Curator — distills a durable Lesson from a run (especially FAIL/INDETERMINATE).

Writes a draft only. Human approval promotes it and rebuilds the KB index so
the Knowledge Agent can retrieve it.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import lessons_dir
from .base import LLMAgent, RunContext, StepOutput, StepRecord
from .knowledge_base import KnowledgeBase
from .llm import strip_fences

_SYSTEM = """You are the Curator agent for post-silicon validation.
Given a run digest (failures, indeterminate checks, citations), distill ONE
durable lesson. Output ONLY valid JSON (no markdown fences):
{
  "title": "...",
  "symptom": "...",
  "root_cause_hypothesis": "...",
  "evidence": [{"check_id": "...", "citation": "..."}],
  "recommendation": "...",
  "scope": "this-part|family|all",
  "confidence": 0.0,
  "tags": ["clone", "rev_id"]
}
Rules:
- Ground the hypothesis in the provided evidence. Do not invent register addresses.
- Distinguish a documented silicon variant / clone-chip mismatch from a broken test.
- confidence is 0..1.
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lesson_draft_path(lesson_id: str) -> Path:
    return lessons_dir() / f"{lesson_id}.draft.json"


def lesson_path(lesson_id: str) -> Path:
    return lessons_dir() / f"{lesson_id}.json"


def write_draft_lesson(lesson: dict[str, Any]) -> dict[str, Any]:
    lid = lesson.get("id") or uuid.uuid4().hex
    lesson = {
        "schema": "psv.lesson/v1",
        "id": lid,
        "status": "draft",
        "created_utc": lesson.get("created_utc") or _now(),
        "title": lesson.get("title") or "Untitled lesson",
        "symptom": lesson.get("symptom") or "",
        "root_cause_hypothesis": lesson.get("root_cause_hypothesis") or "",
        "evidence": lesson.get("evidence") or [],
        "recommendation": lesson.get("recommendation") or "",
        "scope": lesson.get("scope") or "this-part",
        "confidence": float(lesson.get("confidence") or 0),
        "tags": lesson.get("tags") or [],
        "run_id": lesson.get("run_id"),
    }
    lessons_dir().mkdir(parents=True, exist_ok=True)
    lesson_draft_path(lid).write_text(json.dumps(lesson, indent=2), encoding="utf-8")
    return lesson


def list_lessons(*, include_drafts: bool = True) -> list[dict[str, Any]]:
    d = lessons_dir()
    if not d.exists():
        return []
    out = []
    for p in sorted(d.glob("*.json")):
        is_draft = p.name.endswith(".draft.json")
        if is_draft and not include_drafts:
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            data.setdefault("status", "draft" if is_draft else "approved")
            out.append(data)
        except (json.JSONDecodeError, OSError):
            continue
    return out


def load_lesson(lesson_id: str) -> dict[str, Any] | None:
    for p in (lesson_path(lesson_id), lesson_draft_path(lesson_id)):
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def approve_lesson(lesson_id: str) -> dict[str, Any]:
    draft = lesson_draft_path(lesson_id)
    if not draft.exists():
        raise FileNotFoundError(f"no draft lesson '{lesson_id}'")
    data = json.loads(draft.read_text(encoding="utf-8"))
    data["status"] = "approved"
    data["approved_utc"] = _now()
    lesson_path(lesson_id).write_text(json.dumps(data, indent=2), encoding="utf-8")
    draft.unlink(missing_ok=True)
    KnowledgeBase().build_index()
    return data


def delete_lesson(lesson_id: str) -> None:
    lesson_path(lesson_id).unlink(missing_ok=True)
    lesson_draft_path(lesson_id).unlink(missing_ok=True)
    KnowledgeBase().build_index()


class CuratorAgent(LLMAgent):
    name = "curator"
    system_prompt = _SYSTEM

    def run(self, ctx: RunContext, step: StepRecord) -> StepOutput:
        if step.params.get("lesson"):
            draft = write_draft_lesson({**step.params["lesson"], "run_id": ctx.run_id})
        else:
            digest = ctx.blackboard.get("report_payload") or {}
            result = ctx.blackboard.get("run_result")
            if result is not None:
                payload = {
                    "summary": {"total": len(result.results), **result.counts,
                                "overall": "PASS" if result.passed else "FAIL"},
                    "failures": [{"check_id": r.check_id, "expected": r.expected,
                                  "actual": r.actual, "citation": r.citation}
                                 for r in result.results if r.status.value == "FAIL"],
                    "indeterminate": [{"check_id": r.check_id, "citation": r.citation}
                                      for r in result.results if r.status.value == "INDETERMINATE"],
                }
            else:
                payload = digest
            user = f"Run {ctx.run_id} digest:\n{json.dumps(payload, indent=2, default=str)}"
            try:
                raw = strip_fences(self.call(ctx, user, max_tokens=2048))
                parsed = json.loads(raw)
            except (RuntimeError, json.JSONDecodeError, TypeError):
                fails = payload.get("failures") or []
                parsed = {
                    "title": "Run produced failing checks" if fails else "Run completed",
                    "symptom": ", ".join(f["check_id"] for f in fails) or "no FAIL rows",
                    "root_cause_hypothesis": "Recorded automatically (no LLM). Review citations before promoting.",
                    "evidence": [{"check_id": f.get("check_id"), "citation": f.get("citation")} for f in fails],
                    "recommendation": "Review the CodeFix diff and datasheet citations before changing expectations.",
                    "scope": "this-part",
                    "confidence": 0.3,
                    "tags": ["auto"],
                }
            parsed["run_id"] = ctx.run_id
            draft = write_draft_lesson(parsed)

        ctx.blackboard["lesson_id"] = draft["id"]
        ctx.log(f"drafted lesson {draft['id']}", step.id)
        return StepOutput.ok(
            f"draft lesson {draft['id']}: {draft['title']}",
            artifact_refs=[str(lesson_draft_path(draft["id"]))],
            payload={"lesson_id": draft["id"], "status": "draft"},
        )
