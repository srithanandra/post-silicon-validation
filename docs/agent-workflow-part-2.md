# Agent Workflow — Part 2 of 3: Knowledge & Test Generation

Covers **Phases 3–4** of [agent-workflow-plan.md](agent-workflow-plan.md). Depends on Part 1's framework (`psv/agents/` contracts, Orchestrator, run store, endpoints).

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
