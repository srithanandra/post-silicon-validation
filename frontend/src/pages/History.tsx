import { useEffect, useState } from "react";
import { getProject, listReports } from "../api";
import type { Project, ReportSummary } from "../types";
import PageHeader from "../components/PageHeader";

export default function History() {
  const [project, setProject] = useState<Project | null>(null);
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    setError(null);
    Promise.all([getProject(), listReports()])
      .then(([p, r]) => {
        setProject(p);
        setReports(r.reports);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  if (loading) return <div className="loading">Loading history…</div>;

  return (
    <>
      <PageHeader title="History" projectName={project?.name ?? "postsiliconf1"} onRefresh={load} />
      {error && <div className="error-banner">{error}</div>}
      <div className="card">
        <div className="card-title">Validation Reports</div>
        {reports.length === 0 ? (
          <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No reports yet. Run a validation from the Peripheral Dashboard.</p>
        ) : (
          <table className="history-table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Target</th>
                <th>Overall</th>
                <th>Total</th>
                <th>Pass</th>
                <th>Fail</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((r) => (
                <tr key={r.filename}>
                  <td>{r.generated_utc}</td>
                  <td>{r.target}</td>
                  <td>
                    <span className={`status-badge ${r.overall === "PASS" ? "status-pass" : "status-fail"}`}>
                      {r.overall}
                    </span>
                  </td>
                  <td>{r.total}</td>
                  <td style={{ color: "var(--accent-green)" }}>{r.pass}</td>
                  <td style={{ color: "var(--accent-red)" }}>{r.fail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
