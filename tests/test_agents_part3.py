"""Part-3 tests: CodeFix propose/apply/rollback, Curator lessons, Chat.

Self-running; hermetic temp ROOT per test. No Anthropic key required.
"""
import json
import sys
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psv.config as cfg  # noqa: E402
from psv.agents.base import RunContext, StepRecord  # noqa: E402
from psv.agents.lifecycle import StepStatus  # noqa: E402
from psv.agents.store import RunStore  # noqa: E402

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
        citation: "ref c1"
      - id: c2
        name: C2
        access: {op: read32, address: 0x40021004}
        expect: {equals: 0x0}
        citation: "ref c2"
"""

_FIXED = """
target: {name: T, family: F, reference: R}
groups:
  - id: g1
    name: G1
    checks:
      - id: c1
        name: C1
        access: {op: read32, address: 0x40021000}
        expect: {equals: 0x99}
        citation: "ref c1 updated"
      - id: c2
        name: C2
        access: {op: read32, address: 0x40021004}
        expect: {equals: 0x0}
        citation: "ref c2"
"""

# Two checks at the same address with conflicting equals — load_model accepts
# this, but the mock oracle cannot make both PASS.
_CONFLICT = """
target: {name: T, family: F, reference: R}
groups:
  - id: g1
    name: G1
    checks:
      - id: c1
        name: C1
        access: {op: read32, address: 0x40021000}
        expect: {equals: 0x83}
        citation: "ref c1"
      - id: c2
        name: C2
        access: {op: read32, address: 0x40021000}
        expect: {equals: 0x99}
        citation: "ref c2"
"""

_WRITE_OP = _VALID.replace("op: read32", "op: write32", 1)


class TempRoot:
    def __enter__(self):
        self._old = cfg.ROOT
        self.dir = Path(tempfile.mkdtemp(prefix="psv-p3-"))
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


def _seed_active(yaml_text: str = _VALID) -> None:
    from psv.config import active_model_path
    p = active_model_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml_text, encoding="utf-8")


def test_planner_fix_template_gates_apply():
    from psv.agents import planner
    p = planner.build_plan("fix failing checks")
    assert [s.agent_name for s in p.steps] == ["codefix_propose", "codefix_apply", "curator"]
    apply = next(s for s in p.steps if s.agent_name == "codefix_apply")
    assert apply.needs_approval is True
    propose = next(s for s in p.steps if s.agent_name == "codefix_propose")
    assert propose.needs_approval is False


def test_propose_rejects_writes_and_never_touches_active():
    from psv.agents.codefix import propose_model_fix
    from psv.config import active_model_path
    from psv.model.loader import ModelError
    with TempRoot():
        _seed_active()
        before = active_model_path().read_text(encoding="utf-8")
        try:
            propose_model_fix(_WRITE_OP, rationale="should fail")
            raise AssertionError("write op must be rejected")
        except ModelError:
            pass
        assert active_model_path().read_text(encoding="utf-8") == before


def test_apply_requires_confirm_and_promotes_on_oracle_pass():
    from psv.agents.codefix import apply_proposal, propose_model_fix
    from psv.config import active_model_path
    from psv.model.loader import load_model
    with TempRoot():
        _seed_active()
        prop = propose_model_fix(
            _FIXED, rationale="widen c1",
            targeted_check_ids=["c1"], previously_passing_ids=["c2"],
        )
        try:
            apply_proposal(prop["id"], confirm=False)
            raise AssertionError("apply without confirm must fail")
        except PermissionError:
            pass
        assert "equals: 0x83" in active_model_path().read_text(encoding="utf-8")

        result = apply_proposal(prop["id"], confirm=True)
        assert result["ok"] is True
        assert result["rolled_back"] is False
        model = load_model(active_model_path())
        assert model.all_checks()[0].expect.equals == 0x99


def test_apply_rolls_back_conflicting_proposal():
    from psv.agents.codefix import apply_proposal, propose_model_fix
    from psv.config import active_model_path
    with TempRoot():
        _seed_active()
        original = active_model_path().read_text(encoding="utf-8")
        prop = propose_model_fix(
            _CONFLICT, rationale="bad",
            targeted_check_ids=["c1"], previously_passing_ids=["c2"],
        )
        result = apply_proposal(prop["id"], confirm=True)
        assert result["ok"] is False
        assert result["rolled_back"] is True
        assert active_model_path().read_text(encoding="utf-8") == original


def test_indeterminate_never_counts_as_pass():
    from psv.agents.codefix import oracle_ok
    # A check whose address has no mock value (and no expectation the mock
    # builder can satisfy at a missing address) — wait: mock is built from
    # the model, so every check has a value. Use a targeted id that is missing
    # to simulate INDETERMINATE/absent.
    with TempRoot():
        _seed_active()
        ok, reason = oracle_ok(_VALID, targeted=["does.not.exist"], previously_passing=[])
        assert ok is False
        assert "missing" in reason


def test_curator_draft_then_approve_is_searchable():
    from psv.agents.curator_agent import approve_lesson, write_draft_lesson
    from psv.agents.knowledge_base import KnowledgeBase
    from psv.config import documents_dir
    with TempRoot():
        documents_dir().mkdir(parents=True, exist_ok=True)
        (documents_dir() / "notes.md").write_text("unrelated alpha token", encoding="utf-8")
        draft = write_draft_lesson({
            "title": "Clone REV_ID is zero",
            "symptom": "idcode.rev_id FAIL with actual 0",
            "root_cause_hypothesis": "re-marked / clone silicon",
            "evidence": [{"check_id": "idcode.rev_id", "citation": "RM0008"}],
            "recommendation": "Treat REV_ID 0x0 as a clone indicator, not a broken test.",
            "tags": ["clone", "rev_id"],
        })
        kb = KnowledgeBase()
        assert kb.search("clone REV_ID", namespace="lesson")["results"] == []

        approved = approve_lesson(draft["id"])
        assert approved["status"] == "approved"
        hits = kb.search("clone REV_ID", namespace="lesson")
        assert hits["results"], "approved lesson must be retrievable"


def test_chat_never_mutates_and_confirms_side_effects():
    from psv.agents.chat import chat_turn
    from psv.config import active_model_path
    with TempRoot():
        _seed_active()
        before = active_model_path().read_text(encoding="utf-8")
        out = chat_turn("please run validation on gpio")
        assert out["intent"] == "run"
        assert out["needs_confirmation"] is True
        assert out["args"].get("peripheral_id") == "gpio"
        assert active_model_path().read_text(encoding="utf-8") == before

        q = chat_turn("what is the flash size register?", session_id=out["session_id"])
        assert q["needs_confirmation"] is False
        assert q["intent"] == "question"

        fix = chat_turn("fix the failing checks")
        assert fix["intent"] == "fix"
        assert fix["needs_confirmation"] is True


def test_fix_pipeline_pauses_then_applies():
    import time
    from psv.agents.orchestrator import Orchestrator

    def _wait(store, rid, statuses, timeout=30.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            run = store.get_run(rid)
            if run and run["status"] in statuses:
                return run
            time.sleep(0.05)
        raise AssertionError(store.get_run(rid))

    with TempRoot():
        _seed_active()
        orch = Orchestrator(store=RunStore())
        res = orch.start_run("fix failing checks", {
            "proposed_yaml": _FIXED,
            "rationale": "test",
            "lesson": {"title": "c1 widened", "symptom": "c1", "recommendation": "review"},
        })
        rid = res["run_id"]
        _wait(orch.store, rid, {"WAITING_APPROVAL"})
        steps = orch.store.get_steps(rid)
        apply = next(s for s in steps if s["agent_name"] == "codefix_apply")
        assert apply["status"] == "WAITING_APPROVAL"
        propose = next(s for s in steps if s["agent_name"] == "codefix_propose")
        assert propose["status"] == "SUCCEEDED"

        assert orch.approve(rid, apply["id"], "approve")
        run = _wait(orch.store, rid, {"DONE", "FAILED"})
        assert run["status"] == "DONE", run
        from psv.config import active_model_path
        from psv.model.loader import load_model
        assert load_model(active_model_path()).all_checks()[0].expect.equals == 0x99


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
