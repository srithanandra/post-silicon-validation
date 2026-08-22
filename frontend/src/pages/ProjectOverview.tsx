import { useEffect, useRef, useState } from "react";
import {
  activateDraftModel,
  deleteDocument,
  getDraftModel,
  getProject,
  scanDocuments,
  uploadDocument,
} from "../api";
import type { Project } from "../types";
import PageHeader from "../components/PageHeader";

export default function ProjectOverview() {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [draftChecks, setDraftChecks] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    Promise.all([getProject(), getDraftModel()])
      .then(([p, d]) => {
        setProject(p);
        setDraftChecks(d.exists ? d.checks ?? null : null);
        setSelected(new Set(p.documents.map((d) => d.id ?? d.name)));
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const onUpload = async (files: FileList | null) => {
    if (!files?.length) return;
    setError(null);
    try {
      for (const file of Array.from(files)) {
        await uploadDocument(file);
      }
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    }
  };

  const onDelete = async (id: string) => {
    try {
      await deleteDocument(id);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const onScan = async () => {
    if (!project) return;
    const ids = project.documents
      .filter((d) => selected.has(d.id ?? d.name))
      .map((d) => d.id ?? d.name);
    if (!ids.length) {
      setError("Select at least one document to scan.");
      return;
    }
    setScanning(true);
    setError(null);
    try {
      const res = await scanDocuments(ids);
      setDraftChecks(Number(res.summary.checks ?? 0));
      await getDraftModel();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scan failed");
    } finally {
      setScanning(false);
    }
  };

  const onActivate = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await activateDraftModel();
      setDraftChecks(null);
      setNotice(`Activated draft model with ${res.checks} checks.`);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Activate failed");
    }
  };

  if (loading) return <div className="loading">Loading project…</div>;
  if (error && !project) return <div className="error-banner">{error}</div>;
  if (!project) return null;

  return (
    <>
      <PageHeader title="Overview" projectName={project.name} onRefresh={load} />
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="success-banner">{notice}</div>}

      <div className="overview-banner">
        <div className="overview-banner-header">
          <h3>AI Project Overview</h3>
          <span className="tag">summary</span>
        </div>
        <p>{project.summary}</p>
        <div className="spec-grid">
          <div className="spec-item"><label>CORE</label><span>{project.target.core}</span></div>
          <div className="spec-item"><label>MAX CLOCK</label><span>{project.target.max_clock}</span></div>
          <div className="spec-item"><label>FLASH</label><span>{project.target.flash}</span></div>
          <div className="spec-item"><label>RAM</label><span>{project.target.ram}</span></div>
          <div className="spec-item"><label>PACKAGE</label><span>{project.target.package}</span></div>
          <div className="spec-item"><label>PERIPHERALS</label><span>{project.target.peripheral_count}</span></div>
        </div>
        <div className="tag-row">
          {(project.category_tags ?? []).map((t) => (
            <span key={t.label} className="tag">{t.label}: {t.count}</span>
          ))}
          <span className="tag">Planned cases: {project.planned_cases ?? 0}</span>
        </div>
      </div>

      <div className="grid-2 section-gap">
        <div className="card">
          <div className="card-title">Document Library</div>
          {project.documents.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No documents uploaded yet.</p>
          ) : (
            project.documents.map((doc) => {
              const id = doc.id ?? doc.name;
              return (
                <div key={id} className="doc-row">
                  <input
                    type="checkbox"
                    checked={selected.has(id)}
                    onChange={(e) => {
                      const next = new Set(selected);
                      if (e.target.checked) next.add(id);
                      else next.delete(id);
                      setSelected(next);
                    }}
                  />
                  <span className="doc-icon">📄</span>
                  <span className="doc-name">{doc.name}</span>
                  <button type="button" className="doc-delete" onClick={() => onDelete(id)}>🗑</button>
                </div>
              );
            })
          )}
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.txt,.md"
            multiple
            hidden
            onChange={(e) => onUpload(e.target.files)}
          />
          <div className="doc-actions">
            <button type="button" className="btn-secondary" onClick={() => fileRef.current?.click()}>
              📎 Choose Docs
            </button>
            <button type="button" className="btn-primary" onClick={onScan} disabled={scanning}>
              {scanning ? "Scanning…" : "Scan with Claude"}
            </button>
          </div>
          {draftChecks != null && (
            <div className="doc-hint">
              Draft ready: {draftChecks} checks —{" "}
              <button type="button" className="btn-secondary" onClick={onActivate}>Activate draft</button>
            </div>
          )}
          <div className="doc-hint">PDF, TXT, MD (requires ANTHROPIC_API_KEY for scan)</div>
        </div>

        <div className="card">
          <div className="card-title">Project Summary</div>
          <div className="mcu-badge">🔬 {project.target.name}</div>
          <p className="summary-text">{project.summary}</p>
          <div className="memory-grid">
            <div className="memory-item"><label>Flash Base</label><span>{project.memory.flash_base}</span></div>
            <div className="memory-item"><label>Flash Size</label><span>{project.memory.flash_size}</span></div>
            <div className="memory-item"><label>SRAM Base</label><span>{project.memory.sram_base}</span></div>
            <div className="memory-item"><label>SRAM Size</label><span>{project.memory.sram_size}</span></div>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Identified Peripherals</div>
          {project.identified_peripherals.map((p) => (
            <div key={p.name} className="peripheral-row">
              <div>
                <div className="peripheral-name">{p.name}</div>
                <div className="peripheral-desc">{p.description}</div>
              </div>
              <span className="hex-badge">{p.base}</span>
            </div>
          ))}
        </div>

        <div className="card">
          <div className="card-title">Control Registers Map</div>
          {project.register_map.map((r) => (
            <div key={r.name + r.address} className="peripheral-row">
              <div>
                <div className="peripheral-name">{r.name}</div>
                <div className="peripheral-desc">{r.description}</div>
              </div>
              <span className="hex-badge">{r.address}</span>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
