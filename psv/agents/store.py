"""SQLite persistence for agent-run orchestration state.

Boundary invariant (load-bearing): this DB holds ONLY coordination state —
runs, steps, and an append-only events log — plus PATH REFERENCES to artifacts.
All durable domain artifacts (models, reports, memory digests, lessons) stay as
files exactly as the rest of PSV does. Do not store domain blobs here.

Threading: the Orchestrator runs on a background worker while request threads
read for polling/SSE. To stay safe, every method opens its own short-lived
connection (sqlite3 connections are not shareable across threads) in WAL mode
with a busy timeout, so readers and the single writer don't block each other.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import db_path
from .lifecycle import RUN_TERMINAL, RunStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    intent TEXT NOT NULL,
    status TEXT NOT NULL,
    plan_json TEXT,
    current_step_id TEXT,
    error TEXT,
    created_utc TEXT NOT NULL,
    updated_utc TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS steps (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    seq INTEGER NOT NULL,
    agent_name TEXT NOT NULL,
    status TEXT NOT NULL,
    params_json TEXT,
    depends_on_json TEXT,
    input_refs_json TEXT,
    output_refs_json TEXT,
    summary TEXT,
    error TEXT,
    needs_approval INTEGER NOT NULL DEFAULT 0,
    approved_by TEXT,
    approved_utc TEXT,
    started_utc TEXT,
    finished_utc TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    step_id TEXT,
    ts_utc TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_steps_run ON steps(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class RunStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else db_path()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    # ---- runs -----------------------------------------------------------
    def create_run(self, run_id: str, project_id: str, intent: str,
                   plan_json: str | None, status: str) -> None:
        ts = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO runs (id, project_id, intent, status, plan_json, "
                "created_utc, updated_utc) VALUES (?,?,?,?,?,?,?)",
                (run_id, project_id, intent, status, plan_json, ts, ts),
            )

    def update_run(self, run_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_utc"] = _now()
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._connect() as conn:
            conn.execute(f"UPDATE runs SET {cols} WHERE id=?", (*fields.values(), run_id))

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    def list_runs(self, project_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs WHERE project_id=? ORDER BY created_utc DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- steps ----------------------------------------------------------
    def add_steps(self, steps: list[dict[str, Any]]) -> None:
        with self._connect() as conn:
            for s in steps:
                conn.execute(
                    "INSERT INTO steps (id, run_id, seq, agent_name, status, "
                    "params_json, depends_on_json, needs_approval) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (
                        s["id"], s["run_id"], s["seq"], s["agent_name"], s["status"],
                        json.dumps(s.get("params", {})),
                        json.dumps(s.get("depends_on", [])),
                        1 if s.get("needs_approval") else 0,
                    ),
                )

    def update_step(self, step_id: str, **fields: Any) -> None:
        if not fields:
            return
        for jkey in ("output_refs", "input_refs"):
            if jkey in fields:
                fields[f"{jkey}_json"] = json.dumps(fields.pop(jkey))
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._connect() as conn:
            conn.execute(f"UPDATE steps SET {cols} WHERE id=?", (*fields.values(), step_id))

    def get_steps(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM steps WHERE run_id=? ORDER BY seq", (run_id,)
            ).fetchall()
        return [self._decode_step(dict(r)) for r in rows]

    @staticmethod
    def _decode_step(row: dict[str, Any]) -> dict[str, Any]:
        row["params"] = json.loads(row.pop("params_json") or "{}")
        row["depends_on"] = json.loads(row.pop("depends_on_json") or "[]")
        row["output_refs"] = json.loads(row.pop("output_refs_json") or "[]")
        row["input_refs"] = json.loads(row.pop("input_refs_json") or "[]")
        row["needs_approval"] = bool(row["needs_approval"])
        return row

    # ---- events (append-only; id is the SSE cursor) ---------------------
    def append_event(self, run_id: str, step_id: str | None, kind: str,
                     payload: dict[str, Any]) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO events (run_id, step_id, ts_utc, kind, payload_json) "
                "VALUES (?,?,?,?,?)",
                (run_id, step_id, _now(), kind, json.dumps(payload)),
            )
            return int(cur.lastrowid)

    def events_since(self, run_id: str, cursor: int) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE run_id=? AND id>? ORDER BY id",
                (run_id, cursor),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json") or "{}")
            out.append(d)
        return out

    # ---- startup reconciliation ----------------------------------------
    def reconcile_startup(self) -> int:
        """Mark non-terminal runs from a previous process as FAILED.

        A crash mid-run leaves RUNNING/PENDING/PLANNING/WAITING_APPROVAL rows with
        no worker behind them. Resumable pause is future work; for now we fail
        them explicitly rather than silently resume or leave zombies.
        """
        terminal = {s.value for s in RUN_TERMINAL}
        with self._connect() as conn:
            rows = conn.execute("SELECT id FROM runs WHERE status NOT IN (%s)"
                                % ",".join("?" * len(terminal)), tuple(terminal)).fetchall()
            ids = [r["id"] for r in rows]
            ts = _now()
            for rid in ids:
                conn.execute(
                    "UPDATE runs SET status=?, error=?, updated_utc=? WHERE id=?",
                    (RunStatus.FAILED.value, "orphaned by process restart", ts, rid),
                )
                conn.execute(
                    "UPDATE steps SET status=? WHERE run_id=? AND status IN "
                    "('QUEUED','RUNNING','WAITING_APPROVAL')",
                    (RunStatus.FAILED.value, rid),
                )
        return len(ids)
