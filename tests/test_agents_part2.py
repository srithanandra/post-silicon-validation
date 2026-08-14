"""Part-2 tests: Knowledge Base + retrieval, the deterministic generation-pipeline
agents (script/review/promote), and a full stubbed-LLM generate run through the
promote approval gate. Self-running; hermetic temp ROOT per test.
"""
import sys
import time
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psv.config as cfg  # noqa: E402
from psv.agents import indexer  # noqa: E402
from psv.agents.base import RunContext, StepRecord  # noqa: E402
from psv.agents.store import RunStore  # noqa: E402


class TempRoot:
    def __enter__(self):
        self._old = cfg.ROOT
        self.dir = Path(tempfile.mkdtemp(prefix="psv-p2-"))
        cfg.ROOT = self.dir
        return self

    def __exit__(self, *exc):
        cfg.ROOT = self._old
        shutil.rmtree(self.dir, ignore_errors=True)


class _FakeStore:
    def append_event(self, *a, **k):
        pass


def _ctx(run_dir: Path) -> RunContext:
    run_dir.mkdir(parents=True, exist_ok=True)
    return RunContext(run_id="t", project_id="p", store=_FakeStore(), run_dir=run_dir)


def _step(name="s", **params):
    return StepRecord(id="s", run_id="t", seq=0, agent_name=name, params=params)


def _wait_for(store, run_id, statuses, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = store.get_run(run_id)
        if run and run["status"] in statuses:
            return run
        time.sleep(0.1)
    raise AssertionError(f"run {run_id} never reached {statuses}: {store.get_run(run_id)}")


# --------------------------------------------------------------------------
# Indexer / Knowledge Base
# --------------------------------------------------------------------------
def test_indexer_ranks_relevant_chunk():
    chunks = (indexer.chunk_text("The flash size register lives at 0x1FFFF7E0.", "d", "doc", "d")
              + indexer.chunk_text("The ADC has 12-bit resolution and a temperature sensor.", "d", "doc", "d"))
    idx = indexer.build_index(chunks, [])
    top = indexer.query(idx, "flash size register", k=1)
    assert top and "flash size" in top[0]["text"].lower()
    # hex address tokens are retrievable whole
    assert indexer.query(idx, "0x1FFFF7E0", k=1)


def test_knowledge_base_search_and_namespace():
    with TempRoot():
        from psv.agents.knowledge_base import KnowledgeBase
        from psv.config import documents_dir
        documents_dir().mkdir(parents=True, exist_ok=True)
        (documents_dir() / "notes.md").write_text(
            "RCC_CR reset value is 0x00000083 with HSION set.\n\n"
            "GPIOA_CRL reset value is 0x44444444.", encoding="utf-8")
        kb = KnowledgeBase()
        hit = kb.search("RCC_CR reset", k=3)
        assert hit["results"], "expected a doc hit"
        assert hit["context"], "expected a context string"
        # namespace filter: no lessons exist -> empty
        assert kb.search("RCC_CR", namespace="lesson")["results"] == []


def test_knowledge_base_reindex_on_change():
    with TempRoot():
        from psv.agents.knowledge_base import KnowledgeBase
        from psv.config import documents_dir
        documents_dir().mkdir(parents=True, exist_ok=True)
        doc = documents_dir() / "a.txt"
        doc.write_text("alpha token", encoding="utf-8")
        kb = KnowledgeBase()
        assert kb.search("alpha")["results"]
        # add a second doc; staleness must trigger a rebuild that finds it
        (documents_dir() / "b.txt").write_text("bravo token", encoding="utf-8")
        assert kb.search("bravo")["results"], "index did not pick up the new document"


# --------------------------------------------------------------------------
# Deterministic pipeline agents
# --------------------------------------------------------------------------
_VALID = """
target: {name: T, family: F, reference: R}
groups:
  - id: g1
    name: G1
    checks:
      - id: c1
        name: C1
        access: {op: read32, address: 0x40021000}
        expect: {equals: 0x83}
        citation: "ref"
"""


def test_review_passes_valid_and_flags_invalid():
    from psv.agents.review import ReviewAgent
    from psv.agents.draft import draft_path
    from psv.agents.lifecycle import StepStatus
    with TempRoot() as tr:
        ctx = _ctx(tr.dir / "run")
        draft_path(ctx).write_text(_VALID, encoding="utf-8")
        out = ReviewAgent().run(ctx, _step("review"))
        assert out.status is StepStatus.SUCCEEDED, out
        assert out.payload["checked"] == 1

        # a write op must be rejected by the loader-backed gate
        bad = _VALID.replace("op: read32", "op: write32")
        draft_path(ctx).write_text(bad, encoding="utf-8")
        assert ReviewAgent().run(ctx, _step("review")).status is StepStatus.FAILED


def test_script_flags_self_inconsistent_checks():
    from psv.agents.script import ScriptAgent
    from psv.agents.draft import draft_path
    from psv.agents.lifecycle import StepStatus
    with TempRoot() as tr:
        ctx = _ctx(tr.dir / "run")
        draft_path(ctx).write_text(_VALID, encoding="utf-8")
        assert ScriptAgent().run(ctx, _step("script")).status is StepStatus.SUCCEEDED

        # two checks at the same address with different expectations cannot both pass
        clash = _VALID + """      - id: c2
        name: C2
        access: {op: read32, address: 0x40021000}
        expect: {equals: 0x99}
        citation: "ref"
"""
        draft_path(ctx).write_text(clash, encoding="utf-8")
        assert ScriptAgent().run(ctx, _step("script")).status is StepStatus.FAILED


def test_promote_copies_draft_to_active():
    from psv.agents.promote import PromoteAgent
    from psv.agents.draft import draft_path
    from psv.agents.lifecycle import StepStatus
    from psv.config import active_model_path
    from psv.model.loader import load_model
    with TempRoot() as tr:
        ctx = _ctx(tr.dir / "run")
        draft_path(ctx).write_text(_VALID, encoding="utf-8")
        out = PromoteAgent().run(ctx, _step("promote"))
        assert out.status is StepStatus.SUCCEEDED, out
        model = load_model(active_model_path())
        assert [c.id for c in model.all_checks()] == ["c1"]


# --------------------------------------------------------------------------
# Full generate pipeline with a stubbed LLM, through the approval gate
# --------------------------------------------------------------------------
_PLAN_JSON = """{"objectives":["verify identity"],
"modules":[{"peripheral_id":"identification","name":"Device Identification",
"priority":1,"depth":"smoke","rationale":"ids"}],"out_of_scope":[]}"""

_MODULE_YAML = """target: {name: STM32F103C8T6, family: STM32F1, reference: RM0008}
metadata: {core: Cortex-M3, max_clock: 72 MHz, flash: 64 KB, ram: 20 KB, package: LQFP-48}
groups:
  - id: identification
    name: Device Identification
    category: System
    peripheral_id: identification
    color: cyan
    bus: Debug
    checks: []
"""

_CHECKS_YAML = """- id: idcode.dev_id
  name: DBGMCU_IDCODE DEV_ID
  access: {op: read32, address: 0xE0042000, mask: 0xFFF}
  expect: {equals: 0x410}
  citation: "RM0008 DBGMCU_IDCODE DEV_ID = 0x410"
"""


def _fake_llm(system, user, *, max_tokens=4096, model=None, timeout=120):
    if "TestPlan agent" in system:
        return _PLAN_JSON
    if "TestModule agent" in system:
        return _MODULE_YAML
    if "TestCase agent" in system:
        return _CHECKS_YAML
    raise AssertionError(f"unexpected system prompt: {system[:40]!r}")


def test_generate_pipeline_end_to_end_with_approval():
    with TempRoot():
        import psv.agents.orchestrator as orch_mod
        from psv.agents.orchestrator import Orchestrator
        from psv.config import active_model_path
        from psv.model.loader import load_model

        orig = orch_mod.llm_call
        orch_mod.llm_call = _fake_llm
        try:
            orch = Orchestrator(store=RunStore())
            res = orch.start_run("write tests for identification", {"peripheral_id": "identification"})
            rid = res["run_id"]
            # pipeline runs knowledge->testplan->...->review, then pauses at promote
            _wait_for(orch.store, rid, {"WAITING_APPROVAL"})
            steps = orch.store.get_steps(rid)
            promote = next(s for s in steps if s["agent_name"] == "promote")
            assert promote["status"] == "WAITING_APPROVAL"
            # all prior steps succeeded
            prior = [s for s in steps if s["agent_name"] != "promote"]
            assert all(s["status"] == "SUCCEEDED" for s in prior), prior

            # approve -> promote runs -> active model updated
            assert orch.approve(rid, promote["id"], "approve")
            _wait_for(orch.store, rid, {"DONE"})
        finally:
            orch_mod.llm_call = orig

        model = load_model(active_model_path())
        assert [c.id for c in model.all_checks()] == ["idcode.dev_id"], model.all_checks()


def test_generate_llm_error_fails_run_cleanly():
    with TempRoot():
        import psv.agents.orchestrator as orch_mod
        from psv.agents.orchestrator import Orchestrator

        def boom(*a, **k):
            raise RuntimeError("ANTHROPIC_API_KEY is not set")

        orig = orch_mod.llm_call
        orch_mod.llm_call = boom
        try:
            orch = Orchestrator(store=RunStore())
            res = orch.start_run("generate tests", {})
            run = _wait_for(orch.store, res["run_id"], {"FAILED"})
            steps = orch.store.get_steps(res["run_id"])
            tp = next(s for s in steps if s["agent_name"] == "testplan")
            assert tp["status"] == "FAILED"
            assert "ANTHROPIC_API_KEY" in (run["error"] or "") + (tp["summary"] or "")
        finally:
            orch_mod.llm_call = orig


if __name__ == "__main__":
    import traceback
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    raise SystemExit(1 if failures else 0)
