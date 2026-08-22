import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  applyFix,
  approveStep,
  cancelRun,
  getProject,
  getProposal,
  getRun,
  listProposals,
  listRuns,
  startRun,
  subscribeRunEvents,
} from "../api";
import type { FixProposal, FixProposalSummary, Project, RunRecord, RunStatus, StepRecord } from "../types";
import PageHeader from "../components/PageHeader";

const LIVE: RunStatus[] = ["PENDING", "PLANNING", "RUNNING", "WAITING_APPROVAL"];

function statusClass(status: string): string {
  if (status === "DONE" || status === "SUCCEEDED" || status === "PASS") return "status-pass";
  if (status === "FAILED" || status === "ROLLED_BACK") return "status-fail";
  if (status === "WAITING_APPROVAL") return "status-amber";
  if (status === "CANCELLED" || status === "SKIPPED") return "status-pending";
  return "status-pending";
}

export default function Agents() {
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("run");
  const [project, setProject] = useState<Project | null>(null);
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [detail, setDetail] = useState<RunRecord | null>(null);
  const [proposals, setProposals] = useState<FixProposalSummary[]>([]);
  const [proposal, setProposal] = useState<FixProposal | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmApply, setConfirmApply] = useState(false);
  const [intent, setIntent] = useState("run the active model");
  const [mock, setMock] = useState(true);

  const refreshList = () =>
    Promise.all([getProject(), listRuns(), listProposals()])
      .then(([p, r, pr]) => {
        setProject(p);
        setRuns(r.runs);
        setProposals(pr.proposals);
      })
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    void refreshList();
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let stop: (() => void) | undefined;
    const load = () =>
      getRun(selectedId)
        .then(setDetail)
        .catch((e: Error) => setError(e.message));
    void load();
    stop = subscribeRunEvents(selectedId, () => {
      void load();
      void refreshList();
    });
    const poll = window.setInterval(() => {
      void load();
    }, 2500);
    return () => {
      stop?.();
      window.clearInterval(poll);
    };
  }, [selectedId]);

  const waiting = useMemo(
    () => detail?.steps?.find((s) => s.status === "WAITING_APPROVAL") ?? null,
    [detail],
  );

  const select = (id: string) => {
    setError(null);
    setNotice(null);
    setParams({ run: id });
  };

  const onStart = async (value: string) => {
    setBusy(true);
    setError(null);
    try {
      const started = await startRun({ intent: value, mock });
      await refreshList();
      select(started.run_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Start failed");
    } finally {
      setBusy(false);
    }
  };

  const onApprove = async (decision: "approve" | "reject") => {
    if (!detail || !waiting) return;
    setBusy(true);
    setError(null);
    try {
      await approveStep(detail.id, waiting.id, decision);
      setNotice(decision === "approve" ? "Step approved — run resumed." : "Step rejected.");
      setDetail(await getRun(detail.id));
      await refreshList();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  };

  const onCancel = async () => {
    if (!detail) return;
    setBusy(true);
    try {
      await cancelRun(detail.id);
      setDetail(await getRun(detail.id));
      await refreshList();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cancel failed");
    } finally {
      setBusy(false);
    }
  };

  const openProposal = async (id: string) => {
    setError(null);
    try {
      setProposal(await getProposal(id));
      setConfirmApply(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load proposal");
    }
  };

  const onApply = async () => {
    if (!proposal) return;
    setBusy(true);
    setError(null);
    try {
      const result = await applyFix(proposal.id, confirmApply);
      setNotice(
        result.rolled_back
          ? `Rolled back: ${String(result.reason ?? "oracle failed")}`
          : `Applied proposal ${proposal.id.slice(0, 8)}…`,
      );
      setProposal(await getProposal(proposal.id));
      await refreshList();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Apply failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Agents / Runs" projectName={project?.name ?? "postsiliconf1"} onRefresh={() => void refreshList()} />
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="success-banner">{notice}</div>}

      <div className="card section-gap">
        <div className="card-title">Start a run</div>
        <form
          className="run-start-row"
          onSubmit={(e) => {
            e.preventDefault();
            void onStart(intent);
          }}
        >
          <input value={intent} onChange={(e) => setIntent(e.target.value)} placeholder="Intent" />
          <label className="inline-check">
            <input type="checkbox" checked={mock} onChange={(e) => setMock(e.target.checked)} />
            Mock
          </label>
          <button type="submit" className="btn-primary" disabled={busy}>Start</button>
          <button type="button" className="btn-secondary" disabled={busy} onClick={() => void onStart("write tests for identification")}>
            Generate
          </button>
          <button type="button" className="btn-secondary" disabled={busy} onClick={() => void onStart("fix failing checks")}>
            Fix
          </button>
        </form>
      </div>

      <div className="agents-layout">
        <div className="card">
          <div className="card-title">Runs</div>
          {runs.length === 0 ? (
            <p className="muted">No agent runs yet.</p>
          ) : (
            runs.map((r) => (
              <button
                key={r.id}
                type="button"
                className={`run-row${selectedId === r.id ? " active" : ""}`}
                onClick={() => select(r.id)}
              >
                <div>
                  <div className="peripheral-name">{r.intent}</div>
                  <div className="peripheral-desc">{r.created_utc} · {r.id.slice(0, 8)}</div>
                </div>
                <span className={`status-badge ${statusClass(r.status)}`}>{r.status}</span>
              </button>
            ))
          )}
        </div>

        <div className="card">
          <div className="card-title">Run timeline</div>
          {!detail ? (
            <p className="muted">Select a run to watch its steps.</p>
          ) : (
            <>
              <div className="timeline-meta">
                <span className={`status-badge ${statusClass(detail.status)}`}>{detail.status}</span>
                {LIVE.includes(detail.status) && (
                  <button type="button" className="btn-secondary" disabled={busy} onClick={() => void onCancel()}>
                    Cancel
                  </button>
                )}
              </div>
              {detail.error && <div className="error-banner">{detail.error}</div>}
              {(detail.steps ?? []).map((s: StepRecord) => (
                <div key={s.id} className="timeline-step">
                  <span className={`status-badge ${statusClass(s.status)}`}>{s.status}</span>
                  <div>
                    <div className="peripheral-name">{s.seq}. {s.agent_name}</div>
                    <div className="peripheral-desc">{s.summary || s.error || (s.needs_approval ? "Needs approval" : "—")}</div>
                    {s.output_refs?.length > 0 && (
                      <div className="doc-hint">{s.output_refs.map((p) => p.split(/[\\/]/).pop()).join(" · ")}</div>
                    )}
                  </div>
                </div>
              ))}
              {waiting && (
                <div className="approval-box">
                  <p>
                    <strong>{waiting.agent_name}</strong> is paused. Review the draft or CodeFix diff, then approve.
                    Apply still auto-rolls back on mock-oracle regression.
                  </p>
                  <div className="doc-actions">
                    <button type="button" className="btn-primary" disabled={busy} onClick={() => void onApprove("approve")}>
                      Approve
                    </button>
                    <button type="button" className="btn-secondary" disabled={busy} onClick={() => void onApprove("reject")}>
                      Reject
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <div className="card section-gap" style={{ marginTop: 20 }}>
        <div className="card-title">CodeFix proposals (inert until confirmed)</div>
        {proposals.length === 0 ? (
          <p className="muted">No proposals. A FAIL run + Fix intent creates an inert draft.</p>
        ) : (
          proposals.map((p) => (
            <button key={p.id} type="button" className="run-row" onClick={() => void openProposal(p.id)}>
              <div>
                <div className="peripheral-name">{p.rationale || p.id.slice(0, 8)}</div>
                <div className="peripheral-desc">{p.target} · {p.created_utc} · {(p.targeted_check_ids ?? []).join(", ")}</div>
              </div>
              <span className={`status-badge ${statusClass(p.status)}`}>{p.status}</span>
            </button>
          ))
        )}
        {proposal && (
          <div className="proposal-detail">
            <pre className="diff-view">{proposal.diff || "(no diff)"}</pre>
            <label className="inline-check">
              <input type="checkbox" checked={confirmApply} onChange={(e) => setConfirmApply(e.target.checked)} />
              I reviewed the diff and confirm apply (required)
            </label>
            <button type="button" className="btn-primary" disabled={busy || !confirmApply} onClick={() => void onApply()}>
              Apply + re-run oracle
            </button>
          </div>
        )}
      </div>
    </>
  );
}
