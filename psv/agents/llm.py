"""The single Claude primitive every LLM agent funnels through.

Generalized out of psv/extract/claude.py: same auth (config.anthropic_api_key),
same urllib transport, anthropic-version header, code-fence stripping, and
HTTPError -> RuntimeError mapping. Agents supply their own system prompt and
user content; they never re-implement the HTTP.

Part 1 ships no LLM agents, but the primitive lands here now so Parts 2/3 (and
the optional LLM passes) all share one implementation.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from ..config import anthropic_api_key, claude_model


def strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:[a-zA-Z0-9]+)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def llm_call(system: str, user: str, *, max_tokens: int = 4096,
             model: str | None = None, timeout: int = 120) -> str:
    """Send one system+user turn to Claude and return the concatenated text.

    Raises RuntimeError if no API key is configured or the API errors — callers
    map that to HTTP 502, mirroring the existing scan flow.
    """
    api_key = anthropic_api_key()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    body = json.dumps({
        "model": model or claude_model(),
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Claude API error: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Claude API unreachable: {exc}") from exc

    blocks = data.get("content") or []
    return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
