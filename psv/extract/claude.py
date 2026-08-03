"""Call Claude to produce a draft datasheet YAML model from document text."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from ..config import anthropic_api_key, claude_model

_SYSTEM = """You extract post-silicon validation checks from MCU datasheet/reference manual text.
Output ONLY valid YAML (no markdown fences) matching this structure:

target:
  name: ...
  family: ...
  reference: ...
metadata:
  core: ...
  max_clock: ...
  flash: ...
  ram: ...
  package: ...
  summary: ...
  memory:
    flash_base: ...
    flash_size: ...
    sram_base: ...
    sram_size: ...
groups:
  - id: ...
    name: ...
    category: ...
    peripheral_id: ...
    color: blue|green|purple|amber|cyan
    bus: ...
    checks:
      - id: unique.id
        name: ...
        access:
          op: read8|read16|read32
          address: 0x........   # YAML hex integer
        expect:
          equals: ...   # OR one_of: [...] OR in_range: [min, max]
        citation: "RM0008 section ..."

Rules:
- ONLY read8, read16, read32 operations. No writes.
- Every check MUST have citation from the provided text.
- Prefer device ID, flash size, memory map, register reset values.
- Use peripheral_id on groups for UI navigation.
- Do not invent addresses not supported by the text; omit uncertain checks.
"""


def call_claude_for_yaml(document_text: str, existing_yaml: str | None = None) -> str:
    api_key = anthropic_api_key()
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    user_content = f"Document excerpts:\n\n{document_text[:120000]}"
    if existing_yaml:
        user_content += f"\n\nMerge with or replace this existing model where the document adds facts:\n\n{existing_yaml[:40000]}"

    body = json.dumps({
        "model": claude_model(),
        "max_tokens": 8192,
        "system": _SYSTEM,
        "messages": [{"role": "user", "content": user_content}],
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
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Claude API error: {detail}") from exc

    blocks = data.get("content") or []
    text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    text = text.strip()
    text = re.sub(r"^```(?:yaml)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()
