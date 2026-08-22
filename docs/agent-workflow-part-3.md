# Agent Workflow — Part 3 of 3: Failure Loop & Chat

Covers **Phases 5–6** of [agent-workflow-plan.md](agent-workflow-plan.md). Depends on Parts 1 and 2. This is the highest-risk, safety-critical part — built last on purpose.

> **Status: COMPLETE ✅** (2026-08-22, branch `part3-failure-loop-chat` off Part 2). CodeFix Propose is inert (`load_model` + unified diff; never writes `model.yaml`). CodeFix Apply is `confirm:true` + Orchestrator `WAITING_APPROVAL`, with backup → promote → mock-oracle re-run → auto-rollback; INDETERMINATE never counts as pass. `FIRMWARE_CONFIG` / `PSV_SOURCE` stay disabled. Curator writes draft lessons; approve promotes + reindexes so Knowledge can retrieve them. Chat classifies intent, server-enforces `needs_confirmation` for run/generate/fix, and never mutates — Confirm calls `POST /api/agents/runs`. UI: persistent chat dock, Agents/Runs timeline (SSE + approve), Knowledge Base (search, draft vs approved lessons), dashboard tabs wired to run `output_refs`. Verified: `tests/test_agents_part3.py` 8/8.

## Goal
Close the loop: when a test fails, propose and (on approval) apply a fix with auto-rollback, distill a durable lesson, and expose the whole workflow through a conversational front door.

## Scope
- **Phase 5 — Failure loop.**
  - `CodeFix Propose` (LLM, inert draft; validated via `load_model`; never writes active). Pluggable `FixTarget`: `TEST_MODEL` (on), `FIRMWARE_CONFIG` (off), `PSV_SOURCE` (off).
  - `CodeFix Apply` (deterministic; `confirm:true` + Orchestrator approval): backup → promote → re-run → **auto-rollback** on regression. Rollback oracle = MockTransport from the proposed model (avoids clone-chip false rollbacks).
  - `Curator` (LLM): distills a draft Lesson from a run; human approve → promoted + KB reindexed.
- **Phase 6 — Chat Agent.** Conversational entry that classifies intent and returns a confirmable action; never mutates directly. Dispatches confirmed intents to the Part 1 run endpoints. Persistent chat dock in the UI.

## Exit criteria
1. A FAIL routes to a CodeFix proposal (inert) with diff + citations; nothing changes without explicit approval.
2. Apply promotes + re-runs + rolls back on regression; INDETERMINATE never counts as pass.
3. Curator produces a draft lesson that, once approved, is retrievable by the Knowledge Agent.
4. Chat can answer questions and, on confirmation, kick off a run.

## Safety notes
`needs_approval` is server-enforced (never trusted from LLM output) and survives restart. `FIRMWARE_CONFIG`/`PSV_SOURCE` cross PSV's read-only-hardware line (NFR3) and ship disabled; Script-emitted Python is approval-gated and never auto-executed. Rollback guarantees no-regression, not correctness — human review of the diff stays mandatory.
