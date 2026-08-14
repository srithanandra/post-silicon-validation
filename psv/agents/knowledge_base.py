"""Knowledge Base — the durable corpus + retrieval index the workflow grounds on.

Namespaces are kept separate so lesson prose (Part 3) is never confused with
datasheet facts:
  - documents (namespace 'doc')  -> projects/<id>/documents/*.pdf|txt|md
  - lessons   (namespace 'lesson') -> projects/<id>/knowledge/lessons/*.json

Retrieval is lexical (see indexer.py). The index is rebuilt lazily when the
source files' mtime/size signature drifts.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import documents_dir, index_path, lessons_dir
from ..extract.pdf_text import extract_text
from . import indexer

_DOC_SUFFIX = {".pdf", ".txt", ".md"}


class KnowledgeBase:
    def __init__(self) -> None:
        self.documents_dir = documents_dir()
        self.lessons_dir = lessons_dir()
        self.index_path = index_path()

    # ---- corpus ---------------------------------------------------------
    def iter_documents(self) -> list[Path]:
        if not self.documents_dir.exists():
            return []
        return sorted(p for p in self.documents_dir.iterdir()
                      if p.is_file() and p.suffix.lower() in _DOC_SUFFIX)

    def iter_lessons(self) -> list[Path]:
        if not self.lessons_dir.exists():
            return []
        # Only approved lessons (Part 3 writes <id>.json; drafts are <id>.draft.json)
        return sorted(p for p in self.lessons_dir.iterdir()
                      if p.is_file() and p.suffix == ".json" and not p.name.endswith(".draft.json"))

    def _signature(self) -> list[dict[str, Any]]:
        sig = []
        for p in self.iter_documents():
            st = p.stat()
            sig.append({"name": p.name, "namespace": "doc", "mtime": st.st_mtime, "size": st.st_size})
        for p in self.iter_lessons():
            st = p.stat()
            sig.append({"name": p.name, "namespace": "lesson", "mtime": st.st_mtime, "size": st.st_size})
        return sig

    # ---- index ----------------------------------------------------------
    def _lesson_text(self, path: Path) -> str:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return ""
        # Flatten the human-meaningful lesson fields for retrieval.
        parts = [str(data.get(k, "")) for k in
                 ("title", "symptom", "root_cause_hypothesis", "recommendation")]
        for ev in data.get("evidence", []) or []:
            parts.append(str(ev.get("citation", "")))
        return "\n\n".join(p for p in parts if p)

    def build_index(self) -> dict[str, Any]:
        chunks: list[dict[str, Any]] = []
        for p in self.iter_documents():
            try:
                text = extract_text(p)
            except (RuntimeError, ValueError, OSError):
                continue
            chunks.extend(indexer.chunk_text(text, source=p.name, namespace="doc", citation=p.name))
        for p in self.iter_lessons():
            text = self._lesson_text(p)
            if text:
                chunks.extend(indexer.chunk_text(text, source=p.name, namespace="lesson",
                                                 citation=f"lesson:{p.stem}"))
        index = indexer.build_index(chunks, self._signature())
        indexer.write_index(index, self.index_path)
        return index

    def _is_stale(self, index: dict[str, Any] | None) -> bool:
        if not index:
            return True
        return index.get("sources") != self._signature()

    def ensure_index(self) -> dict[str, Any]:
        index = indexer.load_index(self.index_path)
        if self._is_stale(index):
            index = self.build_index()
        return index

    # ---- retrieval ------------------------------------------------------
    def search(self, q: str, k: int = 5, namespace: str = "all") -> dict[str, Any]:
        index = self.ensure_index()
        results = indexer.query(index, q, k=k, namespace=namespace)
        context = self.build_context(results)
        return {"results": results, "context": context}

    @staticmethod
    def build_context(results: list[dict[str, Any]], budget_chars: int = 12000) -> str:
        """Concatenate top chunks with source headers, capped to a char budget —
        ready to splice into an LLM user message (mirrors scan.py's file headers)."""
        out: list[str] = []
        used = 0
        for r in results:
            header = f"--- SOURCE: {r['source']} ---\n"
            body = r["text"]
            block = header + body
            if used + len(block) > budget_chars:
                block = block[: max(0, budget_chars - used)]
            out.append(block)
            used += len(block)
            if used >= budget_chars:
                break
        return "\n\n".join(out)
