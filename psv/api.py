"""FastAPI backend for the post-silicon validation dashboard."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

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
from .config import documents_dir, project_id, probe_uid, report_dir, target_override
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
