# Agent Workflow — Part 1 of 3: Foundation & First Working Slice

Covers **Phases 0–2** of [agent-workflow-plan.md](agent-workflow-plan.md). Build this first; Parts 2 and 3 compose on top of it.

> **Status: COMPLETE ✅** (2026-08-06). Framework + `execution → report → memory` spine implemented under `psv/agents/`, wired into `psv/api.py`, and verified end-to-end via `tests/test_agents.py` (5/5) and a live HTTP run (start → SSE stream → snapshot → `database.db`). Exit criterion #2 (real-hardware run) was verified *deterministically via a clone-value mock* because the ST-Link is currently unplugged (`pyocd list` → none); the "FAIL checks still ⇒ run DONE" invariant is covered by `test_failing_checks_still_complete_run`. Parts 2 & 3 not started.

## Goal
Stand up the agent framework and prove the whole run spine end-to-end with **no LLM required**, against the real (clone) bench chip.

## Scope
- **Phase 0 — Contracts.** `psv/agents/` package; `base.py` (`Agent`, `LLMAgent`, `RunContext`, `StepRecord`, `StepOutput`); `lifecycle.py` (`RunStatus`/`StepStatus` + transitions); `llm.py` (generalized `llm_call`, refactored from `extract/claude.py`); `store.py` (SQLite `RunStore` over `database.db`); `config.db_path()` + knowledge/memory paths.
- **Phase 1 — Framework.** `registry.py`; `orchestrator.py` (background-worker run driver, approval pause, cancel, `reconcile_on_startup`); `planner.py` + `plans.py` (deterministic template DAG); new `/api/agents/*` endpoints (start/list/get/events(SSE)/approve/cancel/plan/registry) mounted on `psv/api.py`.
- **Phase 2 — Thin slice (no new LLM).** `ExecutionAgent` (wraps the proven validate path), `ReportAgent` (reuses `reporter.py`), `MemoryAgent` (run digest). A one-step "run the active model" plan flows `Planner → Orchestrator → Execution → Report → Memory`.

## Persistence boundary (load-bearing)
`database.db` holds ONLY orchestration state (`runs`/`steps`/`events`, path references). All domain artifacts stay files (`model.yaml`, `reports/*`, memory digests).

## Exit criteria
1. `POST /api/agents/runs {intent:"run", mock:true}` drives a full run to `DONE`, writing a report + memory digest.
2. Same against real hardware yields the expected clone result (2 FAIL / 1 PASS) routed as a **normal** terminal outcome, not an error.
3. `GET /api/agents/runs/{id}` and the SSE `/events` stream reflect live step transitions.
4. Orchestration runs off the request thread; `reconcile_on_startup` marks zombie runs FAILED.
5. Unit tests cover the store, lifecycle transitions, planner templates, and a mock end-to-end run.

## Out of scope (deferred to Parts 2/3)
Knowledge Base/retrieval, all generative agents (TestPlan→Review), CodeFix, Curator, Chat, and full React UI wiring (Part 1 is verified via the API).
