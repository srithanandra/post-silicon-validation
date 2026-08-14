# Agent Workflow — Part 2 of 3: Knowledge & Test Generation

Covers **Phases 3–4** of [agent-workflow-plan.md](agent-workflow-plan.md). Depends on Part 1's framework (`psv/agents/` contracts, Orchestrator, run store, endpoints).

> **Status: COMPLETE ✅** (2026-08-14, branch `part2-knowledge-generation` off Part 1). Knowledge Base + lexical BM25 retrieval (`knowledge_base.py`, `indexer.py`, `knowledge_agent.py`) and the `generate` pipeline (`testplan → testmodule → testcase → script → review → promote`) with the promote step gated by the Orchestrator's approval pause. `/api/knowledge/search|reindex|lessons` added; `.env` now auto-loaded so `ANTHROPIC_API_KEY` takes effect. Verified: `tests/test_agents_part2.py` 8/8 (indexer, KB search/namespace/reindex, review/script/promote, full stubbed-LLM generate run through approval, and clean LLM-error failure); full suite 18/18; live HTTP knowledge endpoints against the real 155-chunk datasheet index. **Implementation notes:** Script is deterministic (dry-runs each generated check against a self-built mock) — the LLM address-completion + Python escape-hatch are deferred; the retrieval corpus is currently just the datasheet PDF (register-level facts live in RM0008, not yet uploaded), so generated checks are only as good as the uploaded docs. Part 3 not started.

## Goal
Give the workflow grounded knowledge, then generate test definitions (Groups + Checks) from documents through an approval gate.

## Scope
- **Phase 3 — Knowledge Base + Knowledge Agent.** `knowledge_base.py` (docs + lessons + memory store), `indexer.py` (lexical BM25/TF-IDF, persisted JSON index, atomic writes), `knowledge_agent.py` (retrieval + budget-capped context). KB handle exposed on `RunContext`. `/api/knowledge/*` endpoints. Solves the whole-PDF truncation problem before generation.
- **Phase 4 — Generation pipeline.** `TestPlan → TestModule → TestCase → Script → Review`, each writing to a per-run draft in the existing `model.yaml` shape, ending at the promote-to-active approval gate. Reuses `extract/claude.py` prompt discipline and `loader.load_model` as the validation gate.

## Exit criteria
1. Uploaded docs are chunked, indexed, and retrievable via `/api/knowledge/search`.
2. A "write tests for <peripheral>" plan produces a validated per-run draft; Review blocks malformed/non-read/uncited checks.
3. Human approval promotes the draft to the active model; the existing Execution slice (Part 1) then runs it.

## Key risks carried in
LLM hallucination of addresses/citations (mandatory citations + Review + human approval); retrieval precision (lexical first, Claude rerank optional); single-draft contention (per-run drafts + atomic promote).
