# Agent Workflow — Part 3 of 3: Failure Loop & Chat

Covers **Phases 5–6** of [agent-workflow-plan.md](agent-workflow-plan.md). Depends on Parts 1 and 2. This is the highest-risk, safety-critical part — built last on purpose.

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
