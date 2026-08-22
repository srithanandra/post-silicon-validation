import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getDevice, getPeripheralDetail, getProject, getRun, getRunFile, listRuns, runValidation, startRun } from "../api";
import type { DeviceStatus, PeripheralDetail, Project, RunRecord, StepRecord, ValidationReport } from "../types";
import PageHeader from "../components/PageHeader";

const TABS = ["Overview", "Test Plan", "Test Cases", "Test Scripts", "Execution", "Results"];

const TAB_AGENTS: Record<string, string[]> = {
  "Test Plan": ["testplan", "knowledge"],
  "Test Cases": ["testcase", "testmodule", "review"],
  "Test Scripts": ["script"],
  Execution: ["execution"],
  Results: ["report", "memory"],
};

function stepClass(status: string): string {
  if (status === "SUCCEEDED") return "status-pass";
  if (status === "FAILED" || status === "ROLLED_BACK") return "status-fail";
  if (status === "WAITING_APPROVAL") return "status-amber";
  return "status-pending";
}

function pickRun(runs: RunRecord[], agents: string[]): RunRecord | undefined {
  return runs.find((r) => {
    const intent = (r.intent || "").toLowerCase();
    if (agents.includes("testplan") || agents.includes("testcase") || agents.includes("script")) {
      return /generate|write test|create test|author test|plan test/.test(intent);
    }
    if (agents.includes("execution") || agents.includes("report")) {
      return /run|validat/.test(intent) && !/fix|generate|write test/.test(intent);
    }
    return true;
  }) ?? runs[0];
}

export default function PeripheralDashboard() {
  const { id = "identification" } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [peripheral, setPeripheral] = useState<PeripheralDetail | null>(null);
  const [device, setDevice] = useState<DeviceStatus | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [activeTab, setActiveTab] = useState("Overview");
  const [running, setRunning] = useState(false);
  const [mockMode, setMockMode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [agentRun, setAgentRun] = useState<RunRecord | null>(null);
  const [planArtifact, setPlanArtifact] = useState<Record<string, unknown> | null>(null);
  const [draftText, setDraftText] = useState<string | null>(null);

  const loadPeripheral = () => {
    setError(null);
    getPeripheralDetail(id)
      .then(setPeripheral)
      .catch((e: Error) => setError(e.message));
  };

  useEffect(() => {
    getProject().then(setProject).catch((e: Error) => setError(e.message));
    getDevice().then(setDevice).catch(() => setDevice(null));
  }, []);

  useEffect(loadPeripheral, [id]);

  useEffect(() => {
    if (activeTab === "Overview") return;
    const agents = TAB_AGENTS[activeTab] ?? [];
    listRuns()
      .then(async (r) => {
        const picked = pickRun(r.runs, agents);
        if (!picked) {
          setAgentRun(null);
          return;
        }
        const full = await getRun(picked.id);
        setAgentRun(full);
        if (activeTab === "Test Plan") {
          try {
            const art = await getRunFile(full.id, "plan.json");
            setPlanArtifact(art as Record<string, unknown>);
          } catch {
            setPlanArtifact(null);
          }
        }
        if (activeTab === "Test Cases" || activeTab === "Test Scripts") {
          try {
            const art = await getRunFile(full.id, "model.draft.yaml") as { text?: string };
            setDraftText(art.text ?? null);
          } catch {
            setDraftText(null);
          }
        }
      })
      .catch(() => setAgentRun(null));
  }, [activeTab, id]);

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    try {
      const result = await runValidation({ mock: mockMode, peripheralId: id });
      setReport(result);
      loadPeripheral();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Validation failed");
    } finally {
      setRunning(false);
    }
  };

  const startAgent = async (intent: string) => {
    setRunning(true);
    setError(null);
    try {
      const started = await startRun({ intent, mock: mockMode, peripheral_id: id });
      navigate(`/agents?run=${started.run_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start agent run");
    } finally {
      setRunning(false);
    }
  };

  const tabSteps = (agentRun?.steps ?? []).filter((s) =>
    (TAB_AGENTS[activeTab] ?? []).includes(s.agent_name),
  );

  if (!peripheral) {
    return error ? <div className="error-banner">{error}</div> : <div className="loading">Loading…</div>;
  }

  const stats = report
    ? {
        has_report: true,
        total: report.summary.total,
        passed: report.summary.PASS,
        failed: report.summary.FAIL,
        not_run: 0,
        skipped: 0,
        coverage: peripheral.check_count
          ? Math.round((report.summary.total / peripheral.check_count) * 100)
          : 100,
        success_rate: report.summary.total
          ? Math.round((report.summary.PASS / report.summary.total) * 100)
          : 0,
        overall: report.summary.overall,
      }
    : peripheral.stats ?? {
        has_report: false,
        total: peripheral.check_count,
        passed: 0,
        failed: 0,
        skipped: 0,
        not_run: peripheral.check_count,
        coverage: 0,
        success_rate: 0,
        overall: null,
      };

  const resultRows = report?.results ?? stats.results ?? [];

  return (
    <>
      <PageHeader
        title="Peripheral Dashboard"
        projectName={project?.name ?? "postsiliconf1"}
        onRefresh={handleRun}
      />

      <div className="device-card">
        <div className="device-info">
          <div className="device-info-row">
            <strong>Board:</strong> {device?.board ?? "—"} &nbsp;|&nbsp;
            <strong>Serial:</strong> {device?.serial ?? "—"}
          </div>
          <div className="device-info-row" style={{ marginTop: 4 }}>
            <strong>SWD</strong> — {device?.connected ? "connected" : device?.message ?? "not connected"}
          </div>
        </div>
        <div className="device-status">
          <span className="status-dot" style={{ background: device?.connected ? "var(--accent-green)" : "var(--text-muted)" }} />
          {device?.device_count ?? 0} device(s)
        </div>
        <label style={{ fontSize: 12, color: "var(--text-secondary)", display: "flex", alignItems: "center", gap: 6 }}>
          <input type="checkbox" checked={mockMode} onChange={(e) => setMockMode(e.target.checked)} />
          Mock run (no hardware)
        </label>
        <button className="btn-primary" onClick={handleRun} disabled={running}>
          {running ? "Running…" : "Run Validation"}
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="tab-bar">
        {TABS.map((tab) => (
          <button
            key={tab}
            className={`tab${activeTab === tab ? " active" : ""}`}
            onClick={() => setActiveTab(tab)}
          >
            {tab}
          </button>
        ))}
      </div>

      {activeTab !== "Overview" && (
        <div className="card section-gap">
          <div className="card-title">{activeTab} — agent artifacts</div>
          <p className="muted">
            Wired to the latest matching run's step <code>output_refs</code>
            {agentRun ? ` (${agentRun.id.slice(0, 8)} · ${agentRun.status})` : " (none yet)"}.
          </p>
          <div className="doc-actions">
            {activeTab === "Test Plan" && (
              <button type="button" className="btn-primary" disabled={running} onClick={() => void startAgent(`write tests for ${id}`)}>
                Generate tests
              </button>
            )}
            {activeTab === "Execution" && (
              <button type="button" className="btn-primary" disabled={running} onClick={() => void startAgent("run the active model")}>
                Start agent run
              </button>
            )}
            {activeTab === "Results" && agentRun && (
              <button type="button" className="btn-secondary" onClick={() => navigate(`/agents?run=${agentRun.id}`)}>
                Open run timeline
              </button>
            )}
          </div>
          {tabSteps.length === 0 ? (
            <p className="muted" style={{ marginTop: 12 }}>No matching steps yet. Start a generate or run from Chat or Agents.</p>
          ) : (
            tabSteps.map((s: StepRecord) => (
              <div key={s.id} className="timeline-step">
                <span className={`status-badge ${stepClass(s.status)}`}>{s.status}</span>
                <div>
                  <div className="peripheral-name">{s.agent_name}</div>
                  <div className="peripheral-desc">{s.summary || s.error || "—"}</div>
                  {s.output_refs?.length > 0 && (
                    <div className="doc-hint">{s.output_refs.map((p) => p.split(/[\\/]/).pop()).join(" · ")}</div>
                  )}
                </div>
              </div>
            ))
          )}
          {activeTab === "Test Plan" && planArtifact && (
            <pre className="diff-view">{JSON.stringify(planArtifact, null, 2)}</pre>
          )}
          {(activeTab === "Test Cases" || activeTab === "Test Scripts") && draftText && (
            <pre className="diff-view">{draftText.slice(0, 4000)}</pre>
          )}
          {activeTab === "Test Scripts" && (
            <p className="doc-hint">Script dry-runs declarative checks. Emitted Python is approval-gated and never auto-executed.</p>
          )}
        </div>
      )}

      {(activeTab === "Overview" || activeTab === "Results") && (
      <>
      <div className="overview-banner">
        <div className="overview-banner-header">
          <h3>{peripheral.name} Overview</h3>
          {stats.overall ? (
            <span className={`status-badge ${stats.overall === "PASS" ? "status-pass" : "status-fail"}`}>
              {stats.overall}
            </span>
          ) : (
            <span className="status-badge status-pending">NOT RUN</span>
          )}
        </div>
        <p>
          {peripheral.instance} on {peripheral.bus} bus at {peripheral.base_address}.
          {peripheral.modes !== "—" && ` Supports ${peripheral.modes}.`}
        </p>
      </div>

      <div className="stats-row">
        <div className="stat-card"><div className="stat-label">Total</div><div className="stat-value">{stats.total}</div></div>
        <div className="stat-card"><div className="stat-label">Passed</div><div className="stat-value green">{stats.passed}</div></div>
        <div className="stat-card"><div className="stat-label">Failed</div><div className="stat-value red">{stats.failed}</div></div>
        <div className="stat-card"><div className="stat-label">Skipped</div><div className="stat-value amber">{stats.skipped}</div></div>
        <div className="stat-card"><div className="stat-label">Not Run</div><div className="stat-value">{stats.not_run}</div></div>
        <div className="stat-card"><div className="stat-label">Coverage</div><div className="stat-value blue">{stats.coverage}%</div></div>
        <div className="stat-card"><div className="stat-label">Success</div><div className="stat-value green">{stats.success_rate}%</div></div>
      </div>

      <div className="grid-2 section-gap">
        <div className="card">
          <div className="card-title">Peripheral Information</div>
          <table className="info-table">
            <tbody>
              <tr><td>Instance</td><td>{peripheral.instance}</td></tr>
              <tr><td>Bus</td><td>{peripheral.bus}</td></tr>
              <tr><td>Base Address</td><td>{peripheral.base_address}</td></tr>
              <tr><td>Clock</td><td>{peripheral.clock}</td></tr>
              <tr><td>Modes</td><td>{peripheral.modes}</td></tr>
              <tr><td>Roles</td><td>{peripheral.roles}</td></tr>
              <tr>
                <td>Status</td>
                <td>
                  {stats.overall ? (
                    <span className={`status-badge ${stats.overall === "PASS" ? "status-pass" : "status-fail"}`}>
                      {stats.overall}
                    </span>
                  ) : (
                    <span className="status-badge status-pending">NOT RUN</span>
                  )}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="card">
          <div className="card-title">Validation Coverage</div>
          {peripheral.coverage_items.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>Run validation to populate coverage.</p>
          ) : (
            peripheral.coverage_items.map((item) => (
              <div key={item.label} className="coverage-item">
                <span className="coverage-label">{item.label}</span>
                <div className="coverage-bar-track">
                  <div className="coverage-bar-fill" style={{ width: `${item.percent}%` }} />
                </div>
                <span className="coverage-pct">{item.percent}%</span>
              </div>
            ))
          )}
        </div>
      </div>

      {peripheral.features.length > 0 && (
        <div className="card section-gap">
          <div className="card-title">Feature Summary — {peripheral.name} Functionality</div>
          <div className="grid-3">
            {peripheral.features.map((f) => (
              <div key={f.title} className="feature-card">
                <div className="feature-card-title">{f.title}</div>
                <div className="feature-card-desc">{f.description}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Register Overview</div>
          {resultRows.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No validation results yet.</p>
          ) : (
            resultRows.map((r) => (
              <div key={r.check_id} className="register-row">
                <span className="register-name">{r.name}</span>
                <span className="register-addr">{r.actual_hex ?? r.status}</span>
              </div>
            ))
          )}
        </div>

        {peripheral.pins.length > 0 && (
          <div className="card">
            <div className="card-title">Pin / Signal Configuration</div>
            <div className="pin-grid">
              {peripheral.pins.map((p) => (
                <div key={p.signal}>
                  <div className="pin-item"><label>{p.signal}</label><span>{p.pin}</span></div>
                  <div className="pin-item"><label>Mode</label><span>{p.mode}</span></div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      </>
      )}
    </>
  );
}
