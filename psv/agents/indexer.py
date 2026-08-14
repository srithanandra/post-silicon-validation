"""Offline lexical retrieval index (BM25) over document/lesson chunks.

Deliberately dependency-free and offline (no embeddings API, matching PSV's
urllib-only house style). Precision is adequate for a corpus of a few
datasheets + lessons; the interface is swappable if embeddings are wanted later.

The index is a plain JSON file written atomically (temp + os.replace) so a
concurrent reader never sees a half-written file.
"""
from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_TOKEN = re.compile(r"0x[0-9a-fA-F]+|[a-z0-9_]+")
_K1 = 1.5
_B = 0.75


def tokenize(text: str) -> list[str]:
    """Lowercase word/hex tokens. Hex literals (0x....) are kept whole so a query
    for a register address matches."""
    return _TOKEN.findall(text.lower())


def chunk_text(text: str, source: str, namespace: str, citation: str,
               target_chars: int = 900) -> list[dict[str, Any]]:
    """Split text into ~target_chars chunks on paragraph boundaries."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[dict[str, Any]] = []
    buf: list[str] = []
    size = 0

    def flush():
        nonlocal buf, size
        if buf:
            body = "\n\n".join(buf)
            chunks.append({"source": source, "namespace": namespace,
                           "citation": citation, "text": body})
            buf, size = [], 0

    for para in paras:
        if size + len(para) > target_chars and buf:
            flush()
        buf.append(para)
        size += len(para)
    flush()
    return chunks


def build_index(chunks: list[dict[str, Any]], sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-chunk term frequencies + document frequencies for BM25."""
    df: dict[str, int] = {}
    total_len = 0
    out_chunks = []
    for i, ch in enumerate(chunks):
        terms: dict[str, int] = {}
        for tok in tokenize(ch["text"]):
            terms[tok] = terms.get(tok, 0) + 1
        for term in terms:
            df[term] = df.get(term, 0) + 1
        dl = sum(terms.values())
        total_len += dl
        out_chunks.append({
            "chunk_id": f"c{i}",
            "source": ch["source"],
            "namespace": ch["namespace"],
            "citation": ch["citation"],
            "text": ch["text"],
            "terms": terms,
            "dl": dl,
        })
    n = len(out_chunks)
    return {
        "schema": "psv.kbindex/v1",
        "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": sources,
        "chunks": out_chunks,
        "df": df,
        "n_chunks": n,
        "avgdl": (total_len / n) if n else 0.0,
    }


def write_index(index: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(index), encoding="utf-8")
    os.replace(tmp, path)  # atomic on POSIX and Windows


def load_index(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def query(index: dict[str, Any], q: str, k: int = 5,
          namespace: str | None = None) -> list[dict[str, Any]]:
    """BM25 ranking. namespace in {None|'all','doc','lesson'} filters the corpus."""
    if not index or not index.get("chunks"):
        return []
    n = index["n_chunks"]
    avgdl = index["avgdl"] or 1.0
    df = index["df"]
    q_terms = set(tokenize(q))
    if not q_terms:
        return []

    scored = []
    for ch in index["chunks"]:
        if namespace and namespace != "all" and ch["namespace"] != namespace:
            continue
        score = 0.0
        for term in q_terms:
            tf = ch["terms"].get(term)
            if not tf:
                continue
            idf = math.log(1 + (n - df.get(term, 0) + 0.5) / (df.get(term, 0) + 0.5))
            denom = tf + _K1 * (1 - _B + _B * ch["dl"] / avgdl)
            score += idf * (tf * (_K1 + 1)) / denom
        if score > 0:
            scored.append((score, ch))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [
        {"chunk_id": ch["chunk_id"], "source": ch["source"], "namespace": ch["namespace"],
         "citation": ch["citation"], "text": ch["text"], "score": round(score, 4)}
        for score, ch in scored[:k]
    ]
