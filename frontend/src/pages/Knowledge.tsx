import { useEffect, useRef, useState } from "react";
import {
  approveLesson,
  deleteDocument,
  deleteLesson,
  getProject,
  listLessons,
  listMemory,
  reindexKnowledge,
  searchKnowledge,
  uploadDocument,
} from "../api";
import type { KnowledgeHit, Lesson, MemoryEntry, Project } from "../types";
import PageHeader from "../components/PageHeader";

export default function Knowledge() {
  const [project, setProject] = useState<Project | null>(null);
  const [lessons, setLessons] = useState<Lesson[]>([]);
  const [memory, setMemory] = useState<MemoryEntry[]>([]);
  const [hits, setHits] = useState<KnowledgeHit[]>([]);
  const [query, setQuery] = useState("");
  const [namespace, setNamespace] = useState("all");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<Lesson | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = () => {
    setError(null);
    Promise.all([getProject(), listLessons(), listMemory()])
      .then(([p, l, m]) => {
        setProject(p);
        setLessons(l.lessons);
        setMemory(m.entries);
      })
      .catch((e: Error) => setError(e.message));
  };

  useEffect(load, []);

  const onSearch = async () => {
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await searchKnowledge(query, { k: 8, namespace });
      setHits(res.results);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search failed");
    } finally {
      setBusy(false);
    }
  };

  const onUpload = async (files: FileList | null) => {
    if (!files?.length) return;
    try {
      for (const file of Array.from(files)) await uploadDocument(file);
      setNotice("Document uploaded. Reindex to include it in search.");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    }
  };

  const onDeleteDoc = async (id: string) => {
    try {
      await deleteDocument(id);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  const onReindex = async () => {
    setBusy(true);
    try {
      const res = await reindexKnowledge();
      setNotice(`Index rebuilt: ${res.chunks} chunks.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reindex failed");
    } finally {
      setBusy(false);
    }
  };

  const onApprove = async (id: string) => {
    setBusy(true);
    setError(null);
    try {
      const lesson = await approveLesson(id);
      setNotice(`Approved “${lesson.title}” — Knowledge Agent can retrieve it now.`);
      setSelected(lesson);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Approve failed");
    } finally {
      setBusy(false);
    }
  };

  const onDeleteLesson = async (id: string) => {
    setBusy(true);
    try {
      await deleteLesson(id);
      if (selected?.id === id) setSelected(null);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader title="Knowledge Base" projectName={project?.name ?? "postsiliconf1"} onRefresh={load} />
      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="success-banner">{notice}</div>}

      <div className="card section-gap">
        <div className="card-title">Search</div>
        <form
          className="run-start-row"
          onSubmit={(e) => {
            e.preventDefault();
            void onSearch();
          }}
        >
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Register, flash size, clone REV_ID…" />
          <select value={namespace} onChange={(e) => setNamespace(e.target.value)}>
            <option value="all">all</option>
            <option value="doc">documents</option>
            <option value="lesson">lessons</option>
          </select>
          <button type="submit" className="btn-primary" disabled={busy}>Search</button>
          <button type="button" className="btn-secondary" disabled={busy} onClick={() => void onReindex()}>
            Reindex
          </button>
        </form>
        {hits.map((h, i) => (
          <div key={`${h.source}-${i}`} className="kb-hit">
            <div className="peripheral-name">{h.source}{h.namespace ? ` · ${h.namespace}` : ""}</div>
            <div className="peripheral-desc">{h.text.slice(0, 360)}</div>
          </div>
        ))}
      </div>

      <div className="grid-2 section-gap">
        <div className="card">
          <div className="card-title">Document library</div>
          {(project?.documents ?? []).length === 0 ? (
            <p className="muted">No documents uploaded yet.</p>
          ) : (
            project?.documents.map((doc) => {
              const id = doc.id ?? doc.name;
              return (
                <div key={id} className="doc-row">
                  <span className="doc-icon">📄</span>
                  <span className="doc-name">{doc.name}</span>
                  <button type="button" className="doc-delete" style={{ opacity: 1 }} onClick={() => void onDeleteDoc(id)}>
                    🗑
                  </button>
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
            onChange={(e) => void onUpload(e.target.files)}
          />
          <div className="doc-actions">
            <button type="button" className="btn-secondary" onClick={() => fileRef.current?.click()}>
              📎 Upload
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-title">Run memory</div>
          {memory.length === 0 ? (
            <p className="muted">No memory digests yet.</p>
          ) : (
            memory.map((m) => (
              <div key={m.run_id} className="peripheral-row">
                <div>
                  <div className="peripheral-name">{m.run_id.slice(0, 12)}</div>
                  <div className="peripheral-desc">{m.generated_utc ?? ""}</div>
                </div>
                <span className={`status-badge ${m.overall === "PASS" ? "status-pass" : "status-fail"}`}>
                  {m.overall ?? "—"} · {m.failures ?? 0} fail
                </span>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-title">Lessons (draft vs approved)</div>
          {lessons.length === 0 ? (
            <p className="muted">Curator drafts appear here after a fix/run. Approve to index them.</p>
          ) : (
            lessons.map((l) => (
              <button key={l.id} type="button" className={`run-row${selected?.id === l.id ? " active" : ""}`} onClick={() => setSelected(l)}>
                <div>
                  <div className="peripheral-name">{l.title}</div>
                  <div className="peripheral-desc">{l.symptom}</div>
                </div>
                <span className={`status-badge ${l.status === "approved" ? "status-pass" : "status-amber"}`}>
                  {l.status}
                </span>
              </button>
            ))
          )}
        </div>
        <div className="card">
          <div className="card-title">Lesson detail</div>
          {!selected ? (
            <p className="muted">Select a lesson to review evidence and promote it.</p>
          ) : (
            <>
              <h3 style={{ marginBottom: 8 }}>{selected.title}</h3>
              <p className="summary-text"><strong>Symptom.</strong> {selected.symptom}</p>
              <p className="summary-text"><strong>Hypothesis.</strong> {selected.root_cause_hypothesis}</p>
              <p className="summary-text"><strong>Recommendation.</strong> {selected.recommendation}</p>
              <div className="tag-row">
                <span className="tag">scope: {selected.scope}</span>
                <span className="tag">confidence: {selected.confidence}</span>
                {(selected.tags ?? []).map((t) => <span key={t} className="tag">{t}</span>)}
              </div>
              {(selected.evidence ?? []).map((ev, i) => (
                <div key={i} className="doc-hint">{ev.check_id}: {ev.citation}</div>
              ))}
              <div className="doc-actions">
                {selected.status === "draft" && (
                  <button type="button" className="btn-primary" disabled={busy} onClick={() => void onApprove(selected.id)}>
                    Approve + reindex
                  </button>
                )}
                <button type="button" className="btn-secondary" disabled={busy} onClick={() => void onDeleteLesson(selected.id)}>
                  Delete
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
