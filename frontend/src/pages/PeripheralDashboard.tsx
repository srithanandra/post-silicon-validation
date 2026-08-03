import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { getDevice, getPeripheralDetail, getProject, runValidation } from "../api";
import type { DeviceStatus, PeripheralDetail, Project, ValidationReport } from "../types";
import PageHeader from "../components/PageHeader";

const TABS = ["Overview", "Test Plan", "Test Cases", "Test Scripts", "Execution", "Results"];

export default function PeripheralDashboard() {
  const { id = "identification" } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [peripheral, setPeripheral] = useState<PeripheralDetail | null>(null);
  const [device, setDevice] = useState<DeviceStatus | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [activeTab, setActiveTab] = useState("Overview");
  const [running, setRunning] = useState(false);
  const [mockMode, setMockMode] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
  );
}
