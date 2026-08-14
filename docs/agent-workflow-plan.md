# Plan: Multi-Agent Test Workflow for PSV

**Status:** Plan / design (no code written yet)
**Date:** 2026-08-06
**Scope:** Add the 14-agent test-generation-and-execution workflow (from the reference diagram) on top of the existing Post-Silicon Validation (PSV) app.

This plan was produced by mapping the existing PSV codebase across its subsystems, designing the agent layer against those maps, and reconciling the design conflicts into single decisions. It reflects three product steers:

1. **CodeFix covers all three fix targets** (test-model / firmware-config / PSV-source), safety-scaled.
2. **LLM only where reasoning is needed**; everything else deterministic code.
3. **Plan only** — nothing here is built yet.

---

## 1. Core insight — why this grafts cleanly

The PSV codebase already *is* the bottom half of the diagram; it just isn't agent-driven yet. The mapping is almost 1:1:

| Diagram concept | Already exists in PSV |
|---|---|
| A **test case** | a `Check` (`psv/model/schema.py`) |
| A **test module / area** | a `Group` / peripheral (`DatasheetModel.select_by_peripheral`) |
| **Run the tests for real** | `engine.run()` over a `Transport` (pyOCD / mock) |
| **Write up the results** | `psv/report/reporter.py` (JSON + Markdown) |
| **Docs → structured tests (LLM)** | `psv/extract/scan.py` + `psv/extract/claude.py` (template for every LLM agent) |
| **Propose-then-approve gate** | `model.draft.yaml` → `/api/model/activate` (validate + `shutil.copy`) |
| **Upload your docs (KB step #1)** | `documents_dir()` + `/api/documents` |

Consequence: the new agents mostly **orchestrate and generate** — wrapping primitives that already exist rather than reinventing them. All new code lives in one new package, **`psv/agents/`**, mounted on the existing FastAPI app (`psv/api.py`). Nothing forks the engine, transport, model, or reporter.

The `database.db` file already present in the repo gets a defined purpose (see §4, Persistence).

---

## 2. The 14 agents + Knowledge Base

Legend: **LLM** = calls Claude (reasoning); **Code** = deterministic; **Gate** = has a human approval step.

| # | Agent | Kind | Gate | What it does | New module / reuses |
|---|---|---|---|---|---|
| 1 | **Chat** | LLM | ✓ | Conversational front door; classifies intent, returns a *proposed* action, never mutates | `agents/chat.py` |
| 2 | **Planner** | Hybrid | — | Decides which agents to run + order → a typed DAG. Deterministic templates + optional LLM customization (works with no API key) | `agents/planner.py`, `agents/plans.py` |
| 3 | **Knowledge** | Code | — | Retrieval over the KB (lexical BM25/TF-IDF; optional Claude rerank). Solves the 120k-char truncation problem | `agents/knowledge_agent.py`, `agents/indexer.py` |
| 4 | **TestPlan** | LLM | — | Overall strategy: which peripherals, priority, depth. Emits `plan.json` (not checks yet) | `agents/testplan.py` |
| 5 | **TestModule** | LLM | — | Splits the plan into `Group` skeletons (module = Group = peripheral) | `agents/testmodule.py` |
| 6 | **TestCase** | LLM | — | Writes each `Check` with a **mandatory citation**. Direct analogue of `scan_documents` | `agents/testcase.py` |
| 7 | **Script** | LLM | ✓* | Makes each Check executable — completes `Access`/`Expectation` (declarative-first). Python escape-hatch is gated | `agents/script.py` → `test_scripts/` |
| 8 | **Review** | Code (+opt LLM) | — | Pre-promotion gate: `load_model()`, read-only-op whitelist, mandatory-citation, unique IDs, address-in-bounds | `agents/review.py` reuses `loader._VALID_OPS` |
| 9 | **Execution** | Code | — | Wraps the proven `/api/validate` path: probe guard → `_make_transport` → `engine.run` | `agents/execution.py` |
| 10 | **Report** | Code (+opt LLM) | — | Canonical JSON+MD via `reporter.py`, **plus** optional plain-language narrative | `agents/report.py` |
| 11 | **Memory** | Code | — | Digests each run (counts, failing checks, provenance) to a queryable memory store | `agents/memory_agent.py` |
| 12 | **CodeFix Propose** | LLM | ✓ | Drafts an **inert** fix; validates via `load_model`; never writes active | `agents/codefix.py::propose` |
| 13 | **CodeFix Apply** | Code | ✓ | On explicit approval: backup → promote → re-run → **auto-rollback** | `agents/codefix.py::apply` |
| 14 | **Curator** | LLM | ✓ | Distills a **lesson** from a run; draft → human approve → reindexed into KB | `agents/curator_agent.py` |
| — | **Knowledge Base** | Store | — | Docs + screenshots + saved lessons + run memory + a persisted index | `agents/knowledge_base.py` |

\* Script's gate applies only when it emits executable Python — the one place PSV's structural read-only guarantee doesn't hold.

---

## 3. Agent detail

### Orchestration layer
- **Planner** — given a natural-language intent + project snapshot, produces a typed `Plan` (ordered `StepSpec`s with `agent_name`, params, `depends_on`, `needs_approval`). Hybrid: deterministic templates keyed by intent category (`scan docs`, `plan tests`, `write tests`, `run`, `fix failure`) provide a safe default DAG; the LLM classifies intent and prunes/customizes (scope to one peripheral, skip scan if a draft exists, append the CodeFix branch only if the last run had FAILs). Falls back to pure template with no API key.
- **Orchestrator** (framework component, not a diagram agent) — persists the plan, drives steps respecting `depends_on`, pauses at approval gates, maps FAIL/INDETERMINATE to the CodeFix branch (not to orchestration errors), runs each agent via the registry on a **background worker thread**, emits one progress event per state transition. Enforces single-active-run-per-project initially. `reconcile_on_startup()` marks zombie RUNNING rows FAILED after a restart.

### Generation pipeline (steps 3–4 of the diagram)
- **TestPlan** → `plan.json`: objectives, modules `[{peripheral_id, priority, depth, rationale, citations}]`, out-of-scope. Reads `load_active_model()` for baseline coverage.
- **TestModule** → `Group` skeletons (id/name/category/peripheral_id/bus/instance/base_address/color, empty `checks[]`) written to the per-run draft in the existing `model.yaml` shape.
- **TestCase** → individual `Check`s (`access` + `expect` + mandatory `citation`), one per verifiable datasheet fact. System prompt specializes `extract/claude.py::_SYSTEM`, keeping its two load-bearing rules verbatim: *only read8/read16/read32, no writes* and *every check MUST have a citation*.
- **Script** → completes each Check's `Access`/`Expectation` (resolve width/address, compute shift/mask, normalize expectation). Dry-runs each completed Check over `MockTransport(build_mock_memory(...))` for determinism. Emits optional `test_scripts/<check_id>.py` only for the rare case that can't be a single register read — approval-gated.
- **Review** → deterministic gate: `load_model()` (catches `ModelError`), assert every `Access.op` in `{read8,read16,read32}`, assert non-empty citations, assert globally-unique ids, range-check addresses against `ModelMetadata` flash/sram bounds. Optional cheap LLM sanity pass. A FAIL blocks promotion.

### Execution & reporting (steps 5–6)
- **Execution** → thin orchestrator around `engine.run`. Reuses `device.get_device_status` (probe guard, 503-on-no-probe), `api._make_transport` (mock vs pyOCD), `DatasheetModel.select*`. Preserves INDETERMINATE as first-class. Read-only against hardware by construction.
- **Report** → canonical JSON+MD via `reporter.write_json/write_markdown` (schema `psv.report/v1`, unchanged) + optional LLM narrative written as a `<slug>_<stamp>.narrative.md` sidecar. Additive `narrative` / `run_id` keys only.
- **Memory** → deterministic digest of the `RunResult` to `knowledge/memory/<run_id>.json`: counts, failing + INDETERMINATE checks (expected/actual/citation), provenance pointers. Preserves INDETERMINATE distinct from FAIL.

### Knowledge & learning
- **Knowledge Base** — the durable store + retrieval index: raw docs (`documents_dir`), curated lessons, per-run memory, and a persisted lexical index over docs + lessons, namespaced so lesson prose is never mistaken for datasheet facts.
- **Knowledge** — retrieval: top-k relevant chunks with source + citation, plus a budget-capped concatenated context string ready to splice into another agent's LLM call. This is the RAG layer that fixes the truncation problem in whole-PDF LLM calls.
- **Curator** — distills a durable `Lesson` (symptom, root-cause hypothesis, evidence with citations to docs + specific `check_id`s, recommendation, scope, confidence, tags) from a run — especially FAIL/INDETERMINATE. Writes a **draft** only; human approval promotes it and rebuilds the index. This is where the bench clone reality (REV_ID 0x0, 2 FAIL/1 PASS) becomes a saved lesson instead of being re-litigated each run.

### Human-in-the-loop
- **Chat** — answers questions about the project/last run; for side-effectful asks it returns `{reply, intent, args, needs_confirmation}` and performs no mutation itself. The frontend/Planner dispatches confirmed intents.
- **CodeFix Propose / Apply** — see §5.

---

## 4. Resolved cross-cutting decisions

The design pass surfaced real conflicts between areas. Each is settled here so all agents build on one substrate.

1. **Persistence — SQLite for coordination, files for everything real.**
   `database.db` at `projects/<id>/database.db` (new `config.db_path()`, env `PSV_DB_PATH`) holds **only** orchestration state: `runs`, `steps`, `events` tables. Stdlib `sqlite3`, WAL mode, `foreign_keys=ON`, lazy `CREATE TABLE IF NOT EXISTS` from `project.ensure_project()`. **No new dependency.**
   *All domain artifacts stay files* exactly as today — `model.yaml`, per-run drafts, `reports/*.json+md`, lessons, memory digests. The DB stores **path references**, never blobs. Rationale: durable pause/resume + SSE replay that flat JSON can't give, while preserving every file-based invariant the rest of the app relies on.
   - `runs(id, project_id, intent, status, plan_json, current_step_id, error, created_utc, updated_utc)`
   - `steps(id, run_id, seq, agent_name, status, params_json, depends_on_json, input_refs_json, output_refs_json, summary, error, needs_approval, approved_by, approved_utc, started_utc, finished_utc)`
   - `events(id AUTOINCREMENT, run_id, step_id, ts_utc, kind, payload_json)` — append-only; monotonic id doubles as the SSE `Last-Event-ID` cursor.

2. **One base contract.** `Agent.run(ctx: RunContext, step: StepRecord) -> StepOutput`. `RunContext` carries `run_id`, project paths/model accessors, a **KnowledgeBase handle** (the previously-missing field), the `RunStore` handle, a progress emitter, and `llm_call`. `LLMAgent(Agent)` wraps the LLM plumbing. `StepOutput = {status, artifact_refs, summary, needs_approval, error}`.

3. **One LLM primitive.** `llm_call(system, user, *, max_tokens, model)` in `psv/agents/llm.py`, refactored out of `extract/claude.py` (keeps auth via `config.anthropic_api_key`, urllib transport, `anthropic-version` header, fence-stripping, `HTTPError -> RuntimeError`). Every LLM agent funnels through it.

4. **One execution paradigm.** Planner emits a DAG; the Orchestrator drives it on a background worker thread (LLM steps are ~120s and would otherwise stall FastAPI and the SSE stream). Per-stage operations are internal worker steps, not a parallel user-facing pipeline.

5. **One progress channel + endpoint naming.** SSE at `GET /api/agents/runs/{run_id}/events` (with `Last-Event-ID` replay from the `events` table + heartbeat comments), plus `GET /api/agents/runs/{run_id}` snapshot as poll fallback. Endpoint collision fixed: **`/api/agents/testplan`** for the TestPlan agent; `/api/agents/plan` reserved for the Planner dry-run.

6. **One approval mechanism.** All human gates — CodeFix Apply, promote-generated-tests-to-active, and Script-emitted-Python execution — flow through the Orchestrator's `WAITING_APPROVAL` state + `POST /api/agents/runs/{id}/approve`. `needs_approval` is **server-enforced**, never trusted from LLM output; the pause survives a process restart.

7. **Report / Memory ownership.** Report Agent writes the canonical report; Execution hands off the `RunResult`; Memory records after Report; `run_id` is allocated once by the Planner at run creation.

8. **Shared touchpoints get one owner** to avoid merge/semantic drift: `base.py`, `llm.py`, `reporter.to_dict` additive keys, `PeripheralDashboard.tsx` tabs, and the run-state poll endpoint.

---

## 5. CodeFix — pluggable fix target (all three), safety-scaled

`FixTarget` enum selects what a proposal edits:

| Target | Default | Edits | Guardrails |
|---|---|---|---|
| `TEST_MODEL` | **on** | Wrong expectation / address / citation / tolerance in the datasheet model | Fully inside the existing draft/active + read-only envelope. Rollback oracle = **MockTransport built from the proposed model** (deterministic; avoids the clone chip's always-FAIL trap) |
| `FIRMWARE_CONFIG` | **off** | Firmware / board-config flashed to the chip | **Crosses PSV's read-only-hardware line (NFR3).** Ships disabled behind a config flag; propose-only until writes are explicitly enabled |
| `PSV_SOURCE` | **off** | PSV's own Python source (self-healing) | Broadest blast radius. Sandboxed, disabled, propose-only |

Shared mechanics for all targets:
- **Propose** = inert draft artifact (`proposals/<id>.json`) with proposed content, a unified diff vs. active, rationale, citations, `status:'proposed'`. Validated via `load_model` before persisting (rejects non-read ops / malformed shape). **Never touches active.**
- **Apply** = explicit `confirm:true` + Orchestrator approval only: backup active → validate → promote (`shutil.copy`, reusing the `/api/model/activate` primitive) → re-run the affected group → **auto-rollback** (restore backup) if the rollback oracle isn't satisfied. No LLM in this path — determinism is a safety feature.
- **Rollback oracle** (TEST_MODEL): targeted checks must PASS against the mock model *and* previously-passing checks must not regress; INDETERMINATE never counts as pass. Real-hardware re-run is informational only (because the clone bench chip legitimately FAILs).
- **Correctness caveat:** rollback guarantees well-formedness + no regression, **not** correctness — an LLM could "fix" a test by loosening an expectation to mask a real defect. Therefore the diff + citations are always shown and a human must approve; never auto-apply.

---

## 6. LLM-vs-code assignment

**LLM (reasoning):** Chat, TestPlan, TestModule, TestCase, Script, CodeFix-Propose, Curator.
**Optional LLM (additive):** Review sanity pass, Knowledge rerank, Report narrative, Planner intent-classification.
**Deterministic code:** Execution, Report-core, Memory, Knowledge-retrieval (lexical), Review-core, CodeFix-Apply, Orchestrator, Knowledge-Base index.
**Hybrid:** Planner — deterministic template DAG + optional LLM customization, so the workflow runs with no `ANTHROPIC_API_KEY`.

---

## 7. API surface (new, all mounted on `psv/api.py`)

Orchestration:
- `POST /api/agents/runs` — start a run (Planner → persist plan → schedule Orchestrator → return `{run_id, status, plan}` immediately)
- `GET /api/agents/runs` — list runs (history)
- `GET /api/agents/runs/{run_id}` — run + steps snapshot (poll fallback / reconnect)
- `GET /api/agents/runs/{run_id}/events` — SSE progress stream
- `POST /api/agents/runs/{run_id}/approve` — resume a `WAITING_APPROVAL` step (the only way CodeFix Apply / promote / Script-Python proceeds)
- `POST /api/agents/runs/{run_id}/cancel` — cooperative cancel
- `POST /api/agents/plan` — Planner dry-run (inert preview)
- `GET /api/agents/registry` — available agents + params

Generation / knowledge / fix (invoked as worker steps; a subset also exposed for debug):
- `POST /api/agents/testplan`, `.../modules`, `.../testcases`, `.../script`, `.../review`, `.../execute`, `.../run/promote`
- `GET /api/knowledge/search`, `POST /api/knowledge/reindex`, `GET /api/knowledge/lessons[/{id}]`, `POST /api/knowledge/lessons/{id}/approve`, `DELETE /api/knowledge/lessons/{id}`
- `GET /api/memory[/{run_id}]`
- `POST /api/agents/curator/propose`
- `POST /api/agents/codefix/propose`, `GET /api/agents/codefix/proposals[/{id}]`, `POST /api/agents/codefix/apply`
- `POST /api/agents/chat`, `GET /api/agents/chat/{session_id}`
- `GET /api/agents/report/{filename}` — report + on-demand narrative

Error-mapping convention (reused everywhere): `ModelError -> 400`, Claude/upstream `RuntimeError -> 502`, `TransportError -> 503`, missing artifact `-> 404`.

---

## 8. Frontend surface (`frontend/src`)

- `api.ts` — typed clients over the existing `fetchJson<T>` helper (`startRun`, `getRun`, `approveStep`, `cancelRun`, `planOnly`, `getAgentRegistry`, `searchKnowledge`, `listLessons`, `proposeLesson`, `approveLesson`, `proposeFix`, `applyFix`, `chatTurn`, …), plus `subscribeRunEvents(runId, onEvent)` via native `EventSource` (the one raw-transport exception, like `uploadDocument`'s FormData).
- `types.ts` — new DTOs (`RunRecord`, `StepRecord`, `RunEvent`, `Plan/StepSpec`, `Lesson`, `MemoryEntry`, `FixProposal`, `ApplyResult`, `ChatMessage`, …). Reuse existing `CheckResult`/`ValidationReport` so current renderers are inherited unchanged.
- Wire the currently-inert **`PeripheralDashboard.tsx` tabs** (`Overview / Test Plan / Test Cases / Test Scripts / Execution / Results`) to a run's step `output_refs` — a 1:1 graft of diagram steps 3–6 with zero new navigation. **Single owner** for this component.
- New top-level **Agents / Runs** page (Sidebar + Route): a live `RunTimeline` subscribing via `subscribeRunEvents`.
- New **Knowledge Base** page: document library (reuse ProjectOverview upload/delete), search box, lessons list (draft vs approved).
- Persistent **Chat dock** available on every page.
- **Approval UX** clones the proven `scanDocuments → getDraftModel → activateDraftModel` propose/preview/approve flow: diff preview + explicit Approve/Reject calling `approveStep`. Replace the blocking `window.alert` in `ProjectOverview.onActivate` with inline state; approval is always a deliberate click.

---

## 9. Phased roadmap

- **Phase 0 — Freeze contracts.** The 8 decisions in §4 as `base.py` / `llm.py` / DB schema stubs. No agents yet.
- **Phase 1 — Framework skeleton.** `agents/` package, Orchestrator + registry + lifecycle + SQLite store, SSE/poll endpoints, background worker. Prove it by driving a trivial no-op step end-to-end into the UI.
- **Phase 2 — Thin end-to-end slice (no new LLM).** Execution → Report → Memory, driven by a one-step "run the active model" plan. Validates the whole spine against the real clone chip (2 FAIL/1 PASS routed as normal outcomes). **First genuinely usable milestone.**
- **Phase 3 — Knowledge Base + Knowledge Agent.** Store + lexical index + retrieval, KB handle on `RunContext`. Built before generation (TestCase/Script/Curator all need grounded retrieval; solves the truncation problem).
- **Phase 4 — Generation pipeline.** TestPlan → TestModule → TestCase → Script → Review → promote-to-active gate.
- **Phase 5 — Failure loop.** CodeFix Propose → approve → Apply (backup/re-run/rollback) → Curator lesson → approve → KB reindex. Last because it's the highest-risk, safety-critical path.
- **Phase 6 — Chat Agent.** The conversational front door — cheap once everything it routes to exists.

---

## 10. Top risks

- **Blocking LLM/hardware calls** on a codebase with no async today → the Orchestrator must run off the request thread (solved once in Phase 1).
- **Approval-gate integrity** for CodeFix Apply — server-enforced, restart-survivable, mock-oracle rollback. A bug here breaks PSV's core read-only/no-unapproved-write invariant.
- **LLM hallucination validators can't catch** — a fabricated-but-well-formed citation/address, or Curator mislabeling the clone-chip FAILs as a real defect. Mandatory citations + draft-then-approve are necessary but not sufficient; human review of drafts stays essential.
- **Script-emitted Python = host code execution** — declarative-first, approval-gated, never auto-run.
- **File-level races** (single global draft, `model.yaml` during Apply, `index.json`) → single-active-run-per-project + atomic temp-file (`os.replace`) writes + a lockfile around the Apply critical section.
- **Retrieval quality** — lexical BM25/TF-IDF over dense datasheet prose may have mediocre precision; optional Claude rerank mitigates, embeddings are the upgrade path.
- **Unbounded growth** of `reports/`, memory digests, proposals, chat transcripts, `*.bak` — needs a retention policy.

---

## 11. Open decisions (wanted before Phase 0)

1. **`database.db` placement** — per-project (`projects/<id>/database.db`, recommended) vs. one root-level DB.
2. **Concurrency** — single-active-run-per-project (recommended) vs. multiple concurrent runs.
3. **Auto-inject approved lessons** into TestPlan/TestCase generation (closes the loop, but a bad lesson propagates) vs. retrieve-only-on-query.
4. **Planner model** — reuse `claude_model()` (Sonnet) vs. a cheaper `PSV_PLANNER_MODEL` (Haiku) for intent classification.
5. **Screenshot ingestion** for the KB — Claude vision vs. local OCR vs. human caption only.
6. **`app.py`** — promote it to launch FastAPI + the background worker (the documented "future service layer"), or keep `uvicorn psv.api:app` and start the worker in an app-startup hook.

---

*Appendix — provenance: this plan was synthesized from a codebase-mapping + design pass over the five PSV subsystems (backend/API, domain engine/transport, extraction/LLM layer, frontend, data/persistence) and four agent-design areas (orchestration, generation pipeline, knowledge/memory, human-in-the-loop), followed by a completeness-and-consistency critique that confirmed all 14 diagram agents are covered and flagged the cross-area conflicts resolved in §4.*
