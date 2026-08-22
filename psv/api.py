"""FastAPI backend for the post-silicon validation dashboard."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import asyncio

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .agents.orchestrator import get_orchestrator
from .agents.planner import build_plan
from .agents.registry import describe_all, load_builtin_agents
from .agents.store import RunStore

from .catalog import (
    build_peripheral_categories,
    checks_for_peripheral,
    coverage_for_checks,
    feature_cards,
    group_ids_for_peripheral,
    identified_peripherals,
    latest_report,
    pin_configs,
    register_map,
    stats_for_checks,
)
from .config import documents_dir, project_id, probe_uid, report_dir, runs_dir, target_override
from .device import DeviceStatus, get_device_status
from .engine.runner import run
from .extract.scan import scan_documents
from .mock_memory import build_mock_memory
from .model.loader import ModelError, load_model
from .project import active_model_path, draft_model_path, ensure_project, load_active_model, load_draft_model
from .report.reporter import to_dict, write_json, write_markdown
from .transport.base import TransportError

app = FastAPI(title="Post-Silicon Validation API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_ALLOWED_DOC_SUFFIX = {".pdf", ".txt", ".md"}


class ValidateRequest(BaseModel):
    mock: bool = False
    groups: list[str] | None = None
    peripheral_id: str | None = None
    target_override: str = Field(default_factory=target_override)
    unique_id: str | None = Field(default_factory=probe_uid)


class ScanRequest(BaseModel):
    document_ids: list[str]


class StartRunRequest(BaseModel):
    intent: str = "run the active model"
    mock: bool = False
    groups: list[str] | None = None
    peripheral_id: str | None = None


class ApproveRequest(BaseModel):
    step_id: str
    decision: str = "approve"  # "approve" | "reject"


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class CodeFixProposeRequest(BaseModel):
    proposed_yaml: str | None = None
    rationale: str = ""
    targeted_check_ids: list[str] | None = None
    previously_passing_ids: list[str] | None = None


class CodeFixApplyRequest(BaseModel):
    proposal_id: str
    confirm: bool = False


class CuratorProposeRequest(BaseModel):
    lesson: dict | None = None
    run_id: str | None = None


def _make_transport(mock: bool, model, req: ValidateRequest):
    if mock:
        from .transport.mock_transport import MockTransport
        return MockTransport(build_mock_memory(model)), "mock"
    from .transport.pyocd_transport import PyocdTransport
    return (
        PyocdTransport(target_override=req.target_override, unique_id=req.unique_id),
        "ST-Link (pyOCD)",
    )


def _format_size(num: int) -> str:
    if num >= 1_000_000:
        return f"{num / 1_000_000:.1f} MB"
    if num >= 1000:
        return f"{num / 1000:.0f} KB"
    return f"{num} B"


def _list_documents() -> list[dict[str, Any]]:
    ensure_project()
    docs = []
    for path in sorted(documents_dir().iterdir()):
        if path.is_file() and path.suffix.lower() in _ALLOWED_DOC_SUFFIX:
            stat = path.stat()
            docs.append({
                "id": path.name,
                "name": path.name,
                "size": _format_size(stat.st_size),
                "uploaded_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            })
    return docs


def _resolve_document(name: str) -> Path:
    path = documents_dir() / name
    if not path.exists() or ".." in name:
        raise HTTPException(status_code=404, detail="document not found")
    return path


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/device")
def device_status():
    try:
        st = get_device_status()
    except Exception as exc:  # noqa: BLE001
        st = DeviceStatus(
            probe_found=False,
            connected=False,
            probe_label="ST-Link (pyOCD)",
            message=str(exc),
        )
    return {
        "probe_found": st.probe_found,
        "connected": st.connected,
        "probe_label": st.probe_label,
        "unique_id": st.unique_id,
        "board": st.board,
        "serial": st.serial,
        "target_type": st.target_type,
        "message": st.message,
        "device_count": 1 if st.connected else 0,
    }


@app.get("/api/project")
def get_project():
    model = load_active_model()
    meta = model.metadata
    cats = build_peripheral_categories(model)
    draft = load_draft_model()
    return {
        "id": project_id(),
        "name": project_id(),
        "target": {
            "name": model.target_name,
            "family": model.family,
            "reference": model.reference,
            "core": meta.core,
            "max_clock": meta.max_clock,
            "flash": meta.flash,
            "ram": meta.ram,
            "package": meta.package,
            "peripheral_count": sum(len(c["items"]) for c in cats),
        },
        "summary": meta.summary or f"Validation project for {model.target_name}.",
        "memory": {
            "flash_base": meta.flash_base,
            "flash_size": meta.flash_size,
            "sram_base": meta.sram_base,
            "sram_size": meta.sram_size,
        },
        "documents": _list_documents(),
        "identified_peripherals": identified_peripherals(model),
        "register_map": register_map(model),
        "groups": [{"id": g.id, "name": g.name, "check_count": len(g.checks)} for g in model.groups],
        "category_tags": [
            {"label": c["category"], "count": len(c["items"])} for c in cats
        ],
        "planned_cases": len(model.all_checks()),
        "has_draft": draft is not None,
        "draft_checks": len(draft.all_checks()) if draft else 0,
    }


@app.get("/api/peripherals")
def get_peripherals():
    model = load_active_model()
    return {"categories": build_peripheral_categories(model)}


@app.get("/api/peripherals/{peripheral_id}")
def get_peripheral_detail(peripheral_id: str):
    model = load_active_model()
    pairs = checks_for_peripheral(model, peripheral_id)
    if not pairs:
        raise HTTPException(status_code=404, detail=f"peripheral '{peripheral_id}' not found")

    group = pairs[0][0]
    check_ids = {c.id for _g, c in pairs}
    report = latest_report()
    stats = stats_for_checks(check_ids, len(check_ids), report)
    cov = coverage_for_checks(check_ids, report)

    for cat in build_peripheral_categories(model):
        for item in cat["items"]:
            if item["id"] == peripheral_id:
                return {
                    "category": cat["category"],
                    "color": cat["color"],
                    **item,
                    "instance": group.instance or group.name,
                    "bus": group.bus or item.get("bus", "—"),
                    "base_address": group.base_address or "—",
                    "clock": group.clock or "—",
                    "modes": group.modes or "—",
                    "roles": group.roles or "—",
                    "pins": pin_configs(model, peripheral_id),
                    "features": feature_cards(model, peripheral_id),
                    "coverage_items": [
                        {"label": x["label"], "percent": x["percent"]} for x in cov
                    ],
                    "stats": stats,
                }
    raise HTTPException(status_code=404, detail=f"peripheral '{peripheral_id}' not found")


@app.post("/api/validate")
def validate(req: ValidateRequest):
    model = load_active_model()
    if req.peripheral_id:
        selected = model.select_by_peripheral(req.peripheral_id)
    elif req.groups:
        selected = model.select(req.groups)
    else:
        selected = list(model.groups)

    if not selected:
        raise HTTPException(status_code=400, detail="no matching checks to run")

    if not req.mock:
        dev = get_device_status()
        if not dev.probe_found:
            raise HTTPException(status_code=503, detail="no debug probe found; connect ST-Link or set mock: true")

    transport, probe_label = _make_transport(req.mock, model, req)
    try:
        with transport:
            result = run(transport, model, groups=selected)
    except TransportError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    ts = datetime.now(timezone.utc)
    stamp = ts.strftime("%Y%m%dT%H%M%SZ")
    iso = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = model.target_name.replace("/", "_").replace(" ", "_")
    rdir = report_dir()
    json_path = write_json(result, rdir / f"{slug}_{stamp}.json", timestamp=iso, probe=probe_label)
    md_path = write_markdown(result, rdir / f"{slug}_{stamp}.md", timestamp=iso, probe=probe_label)

    payload = to_dict(result, iso, probe_label)
    payload["report_files"] = {"json": json_path.name, "markdown": md_path.name}
    return payload


@app.get("/api/documents")
def list_documents():
    ensure_project()
    return {"documents": _list_documents()}


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)):
    ensure_project()
    if not file.filename:
        raise HTTPException(status_code=400, detail="missing filename")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in _ALLOWED_DOC_SUFFIX:
        raise HTTPException(status_code=400, detail=f"unsupported type {suffix}")
    safe = Path(file.filename).name
    dest = documents_dir() / safe
    content = await file.read()
    dest.write_bytes(content)
    return {"id": safe, "name": safe, "size": _format_size(len(content))}


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str):
    path = _resolve_document(doc_id)
    path.unlink(missing_ok=True)
    return {"deleted": doc_id}


@app.post("/api/documents/scan")
def scan_docs(req: ScanRequest):
    paths = [_resolve_document(doc_id) for doc_id in req.document_ids]
    try:
        _yaml_text, summary = scan_documents(paths)
    except ModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "ok", "summary": summary}


@app.get("/api/model/draft")
def get_draft():
    draft = load_draft_model()
    if draft is None:
        return {"exists": False}
    return {
        "exists": True,
        "target": draft.target_name,
        "groups": len(draft.groups),
        "checks": len(draft.all_checks()),
    }


@app.post("/api/model/activate")
def activate_draft():
    draft = draft_model_path()
    if not draft.exists():
        raise HTTPException(status_code=404, detail="no draft model to activate")
    try:
        load_model(draft)
    except ModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    shutil.copy(draft, active_model_path())
    model = load_active_model()
    return {"activated": True, "checks": len(model.all_checks())}


@app.get("/api/reports")
def list_reports():
    rdir = report_dir()
    if not rdir.exists():
        return {"reports": []}
    reports = []
    for p in sorted(rdir.glob("*.json"), reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            reports.append({
                "filename": p.name,
                "generated_utc": data.get("generated_utc"),
                "target": data.get("target", {}).get("name"),
                "overall": data.get("summary", {}).get("overall"),
                "total": data.get("summary", {}).get("total"),
                "pass": data.get("summary", {}).get("PASS"),
                "fail": data.get("summary", {}).get("FAIL"),
            })
        except (json.JSONDecodeError, OSError):
            continue
    return {"reports": reports}


@app.get("/api/reports/{filename}")
def get_report(filename: str):
    path = report_dir() / filename
    if not path.exists() or path.suffix != ".json":
        raise HTTPException(status_code=404, detail="report not found")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Agent workflow (Part 1: foundation & first working slice)
# ---------------------------------------------------------------------------
_TERMINAL_RUN = {"DONE", "FAILED", "CANCELLED"}


@app.on_event("startup")
def _agents_startup() -> None:
    # Mark runs orphaned by a previous process as FAILED; register agents.
    load_builtin_agents()
    get_orchestrator().reconcile_on_startup()


@app.get("/api/agents/registry")
def agents_registry():
    load_builtin_agents()
    return {"agents": describe_all()}


@app.post("/api/agents/plan")
def agents_plan(req: StartRunRequest):
    """Dry-run the Planner: return the proposed step DAG without executing."""
    plan = build_plan(req.intent, {"mock": req.mock, "groups": req.groups,
                                    "peripheral_id": req.peripheral_id})
    return plan.to_json()


@app.post("/api/agents/runs")
def agents_start_run(req: StartRunRequest):
    return get_orchestrator().start_run(
        req.intent, {"mock": req.mock, "groups": req.groups, "peripheral_id": req.peripheral_id})


@app.get("/api/agents/runs")
def agents_list_runs():
    return {"runs": RunStore().list_runs(project_id())}


@app.get("/api/agents/runs/{run_id}")
def agents_get_run(run_id: str):
    store = RunStore()
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    run["steps"] = store.get_steps(run_id)
    return run


@app.post("/api/agents/runs/{run_id}/approve")
def agents_approve(run_id: str, req: ApproveRequest):
    if not get_orchestrator().approve(run_id, req.step_id, req.decision):
        raise HTTPException(status_code=409, detail="run is not awaiting approval")
    return {"ok": True, "decision": req.decision}


@app.post("/api/agents/runs/{run_id}/cancel")
def agents_cancel(run_id: str):
    if not get_orchestrator().cancel(run_id):
        raise HTTPException(status_code=409, detail="run is not cancellable")
    return {"ok": True}


_ALLOWED_RUN_FILES = {"plan.json", "review.json", "model.draft.yaml"}


@app.get("/api/agents/runs/{run_id}/files/{filename}")
def agents_run_file(run_id: str, filename: str):
    """Serve a known per-run artifact (dashboard tabs). Paths stay inside the run dir."""
    if filename not in _ALLOWED_RUN_FILES:
        raise HTTPException(status_code=404, detail="artifact not found")
    if RunStore().get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="run not found")
    run_root = (runs_dir() / run_id).resolve()
    path = (run_root / filename).resolve()
    try:
        path.relative_to(run_root)
    except ValueError:
        raise HTTPException(status_code=404, detail="artifact not found") from None
    if not path.is_file():
        raise HTTPException(status_code=404, detail="artifact not found")
    text = path.read_text(encoding="utf-8")
    if filename.endswith(".json"):
        return json.loads(text)
    return {"filename": filename, "text": text}


@app.get("/api/agents/runs/{run_id}/events")
async def agents_events(run_id: str, request: Request):
    store = RunStore()
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="run not found")
    last = request.headers.get("last-event-id")
    cursor = int(last) if last and last.isdigit() else 0

    async def gen():
        nonlocal cursor
        idle = 0
        while True:
            events = store.events_since(run_id, cursor)
            if events:
                for e in events:
                    cursor = e["id"]
                    yield (f"id: {e['id']}\nevent: {e['kind']}\n"
                           f"data: {json.dumps(e['payload'])}\n\n")
                    if e["kind"] == "done":
                        return
                continue
            # No new events: stop if the run already finished (done may predate cursor)
            run = store.get_run(run_id)
            if run and run["status"] in _TERMINAL_RUN:
                yield (f"event: done\ndata: {json.dumps({'status': run['status']})}\n\n")
                return
            await asyncio.sleep(0.5)
            idle += 1
            if idle % 20 == 0:
                yield ": heartbeat\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------------
# Knowledge Base (Part 2: retrieval over documents + lessons)
# ---------------------------------------------------------------------------
@app.get("/api/knowledge/search")
def knowledge_search(q: str, k: int = 5, namespace: str = "all"):
    from .agents.knowledge_base import KnowledgeBase
    if not q.strip():
        raise HTTPException(status_code=400, detail="query 'q' is required")
    return KnowledgeBase().search(q, k=k, namespace=namespace)


@app.post("/api/knowledge/reindex")
def knowledge_reindex():
    from .agents.knowledge_base import KnowledgeBase
    idx = KnowledgeBase().build_index()
    return {"chunks": idx["n_chunks"], "sources": idx["sources"], "built_utc": idx["built_utc"]}


@app.get("/api/knowledge/lessons")
def knowledge_lessons():
    from .agents.curator_agent import list_lessons
    return {"lessons": list_lessons(include_drafts=True)}


@app.get("/api/knowledge/lessons/{lesson_id}")
def knowledge_get_lesson(lesson_id: str):
    from .agents.curator_agent import load_lesson
    lesson = load_lesson(lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="lesson not found")
    return lesson


@app.post("/api/knowledge/lessons/{lesson_id}/approve")
def knowledge_approve_lesson(lesson_id: str):
    from .agents.curator_agent import approve_lesson
    try:
        return approve_lesson(lesson_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/knowledge/lessons/{lesson_id}")
def knowledge_delete_lesson(lesson_id: str):
    from .agents.curator_agent import delete_lesson
    delete_lesson(lesson_id)
    return {"deleted": lesson_id}


@app.get("/api/memory")
def memory_list():
    from .config import memory_dir
    mdir = memory_dir()
    if not mdir.exists():
        return {"entries": []}
    entries = []
    for p in sorted(mdir.glob("*.json"), reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            entries.append({
                "run_id": data.get("run_id", p.stem),
                "generated_utc": data.get("generated_utc"),
                "overall": data.get("summary", {}).get("overall"),
                "failures": len(data.get("failures") or []),
            })
        except (json.JSONDecodeError, OSError):
            continue
    return {"entries": entries}


@app.get("/api/memory/{run_id}")
def memory_get(run_id: str):
    from .config import memory_dir
    path = memory_dir() / f"{run_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="memory digest not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/api/agents/curator/propose")
def curator_propose(req: CuratorProposeRequest):
    from .agents.curator_agent import write_draft_lesson
    if not req.lesson:
        raise HTTPException(status_code=400, detail="lesson body is required")
    lesson = dict(req.lesson)
    if req.run_id:
        lesson["run_id"] = req.run_id
    return write_draft_lesson(lesson)


@app.post("/api/agents/codefix/propose")
def codefix_propose(req: CodeFixProposeRequest):
    from .agents.codefix import propose_model_fix
    from .model.loader import ModelError
    if not req.proposed_yaml:
        raise HTTPException(status_code=400, detail="proposed_yaml is required (LLM propose goes through a run)")
    try:
        return propose_model_fix(
            req.proposed_yaml,
            rationale=req.rationale,
            targeted_check_ids=req.targeted_check_ids,
            previously_passing_ids=req.previously_passing_ids,
        )
    except ModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/api/agents/codefix/proposals")
def codefix_list_proposals():
    from .agents.codefix import list_proposals
    return {"proposals": list_proposals()}


@app.get("/api/agents/codefix/proposals/{proposal_id}")
def codefix_get_proposal(proposal_id: str):
    from .agents.codefix import load_proposal
    try:
        return load_proposal(proposal_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="proposal not found")


@app.post("/api/agents/codefix/apply")
def codefix_apply(req: CodeFixApplyRequest):
    from .agents.codefix import apply_proposal
    try:
        return apply_proposal(req.proposal_id, confirm=req.confirm)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="proposal not found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/agents/chat")
def agents_chat(req: ChatRequest):
    from .agents.chat import chat_turn
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message is required")
    return chat_turn(req.message, req.session_id)


@app.get("/api/agents/chat/{session_id}")
def agents_chat_session(session_id: str):
    from .agents.chat import load_session
    session = load_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="chat session not found")
    return session
