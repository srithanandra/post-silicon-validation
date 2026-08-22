import type {
  ApplyResult,
  ChatSession,
  ChatTurn,
  DeviceStatus,
  DraftModelInfo,
  FixProposal,
  FixProposalSummary,
  KnowledgeSearchResult,
  Lesson,
  MemoryEntry,
  PeripheralCategory,
  PeripheralDetail,
  Plan,
  Project,
  ReportSummary,
  RunEvent,
  RunRecord,
  StartRunResult,
  ValidationReport,
} from "./types";

const BASE = "/api";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let msg = `Request failed: ${res.status}`;
    try {
      const body = await res.json();
      if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      msg = await res.text().catch(() => msg);
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export function getProject(): Promise<Project> {
  return fetchJson<Project>(`${BASE}/project`);
}

export function getDevice(): Promise<DeviceStatus> {
  return fetchJson<DeviceStatus>(`${BASE}/device`);
}

export function getPeripherals(): Promise<{ categories: PeripheralCategory[] }> {
  return fetchJson(`${BASE}/peripherals`);
}

export function getPeripheralDetail(id: string): Promise<PeripheralDetail> {
  return fetchJson<PeripheralDetail>(`${BASE}/peripherals/${id}`);
}

export function runValidation(options?: {
  mock?: boolean;
  peripheralId?: string;
}): Promise<ValidationReport> {
  return fetchJson<ValidationReport>(`${BASE}/validate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mock: options?.mock ?? false,
      peripheral_id: options?.peripheralId ?? null,
    }),
  });
}

export function listReports(): Promise<{ reports: ReportSummary[] }> {
  return fetchJson(`${BASE}/reports`);
}

export function getReport(filename: string): Promise<ValidationReport> {
  return fetchJson<ValidationReport>(`${BASE}/reports/${filename}`);
}

export async function uploadDocument(file: File): Promise<void> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/documents`, { method: "POST", body: form });
  if (!res.ok) {
    throw new Error(await res.text());
  }
}

export function deleteDocument(id: string): Promise<void> {
  return fetchJson(`${BASE}/documents/${encodeURIComponent(id)}`, { method: "DELETE" }).then(() => undefined);
}

export function scanDocuments(documentIds: string[]): Promise<{ summary: Record<string, unknown> }> {
  return fetchJson(`${BASE}/documents/scan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ document_ids: documentIds }),
  });
}

export function getDraftModel(): Promise<DraftModelInfo> {
  return fetchJson(`${BASE}/model/draft`);
}

export function activateDraftModel(): Promise<{ checks: number }> {
  return fetchJson(`${BASE}/model/activate`, { method: "POST" });
}

export function startRun(body: {
  intent: string;
  mock?: boolean;
  groups?: string[];
  peripheral_id?: string;
}): Promise<StartRunResult> {
  return fetchJson<StartRunResult>(`${BASE}/agents/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function listRuns(): Promise<{ runs: RunRecord[] }> {
  return fetchJson(`${BASE}/agents/runs`);
}

export function getRun(runId: string): Promise<RunRecord> {
  return fetchJson<RunRecord>(`${BASE}/agents/runs/${runId}`);
}

export function approveStep(
  runId: string,
  stepId: string,
  decision: "approve" | "reject" = "approve",
): Promise<{ ok: boolean; decision: string }> {
  return fetchJson(`${BASE}/agents/runs/${runId}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ step_id: stepId, decision }),
  });
}

export function cancelRun(runId: string): Promise<{ ok: boolean }> {
  return fetchJson(`${BASE}/agents/runs/${runId}/cancel`, { method: "POST" });
}

export function planOnly(body: {
  intent: string;
  mock?: boolean;
  groups?: string[];
  peripheral_id?: string;
}): Promise<Plan> {
  return fetchJson<Plan>(`${BASE}/agents/plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function getAgentRegistry(): Promise<{ agents: Record<string, unknown>[] }> {
  return fetchJson(`${BASE}/agents/registry`);
}

export function getRunFile(runId: string, filename: string): Promise<unknown> {
  return fetchJson(`${BASE}/agents/runs/${runId}/files/${encodeURIComponent(filename)}`);
}

export function searchKnowledge(
  q: string,
  opts?: { k?: number; namespace?: string },
): Promise<KnowledgeSearchResult> {
  const params = new URLSearchParams({ q });
  if (opts?.k != null) params.set("k", String(opts.k));
  if (opts?.namespace) params.set("namespace", opts.namespace);
  return fetchJson(`${BASE}/knowledge/search?${params}`);
}

export function reindexKnowledge(): Promise<{ chunks: number; sources: unknown; built_utc: string }> {
  return fetchJson(`${BASE}/knowledge/reindex`, { method: "POST" });
}

export function listLessons(): Promise<{ lessons: Lesson[] }> {
  return fetchJson(`${BASE}/knowledge/lessons`);
}

export function getLesson(id: string): Promise<Lesson> {
  return fetchJson<Lesson>(`${BASE}/knowledge/lessons/${encodeURIComponent(id)}`);
}

export function proposeLesson(lesson: Partial<Lesson>, runId?: string): Promise<Lesson> {
  return fetchJson<Lesson>(`${BASE}/agents/curator/propose`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lesson, run_id: runId }),
  });
}

export function approveLesson(id: string): Promise<Lesson> {
  return fetchJson<Lesson>(`${BASE}/knowledge/lessons/${encodeURIComponent(id)}/approve`, {
    method: "POST",
  });
}

export function deleteLesson(id: string): Promise<void> {
  return fetchJson(`${BASE}/knowledge/lessons/${encodeURIComponent(id)}`, {
    method: "DELETE",
  }).then(() => undefined);
}

export function listMemory(): Promise<{ entries: MemoryEntry[] }> {
  return fetchJson(`${BASE}/memory`);
}

export function getMemory(runId: string): Promise<Record<string, unknown>> {
  return fetchJson(`${BASE}/memory/${encodeURIComponent(runId)}`);
}

export function proposeFix(body: {
  proposed_yaml: string;
  rationale?: string;
  targeted_check_ids?: string[];
  previously_passing_ids?: string[];
}): Promise<FixProposal> {
  return fetchJson<FixProposal>(`${BASE}/agents/codefix/propose`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function listProposals(): Promise<{ proposals: FixProposalSummary[] }> {
  return fetchJson(`${BASE}/agents/codefix/proposals`);
}

export function getProposal(id: string): Promise<FixProposal> {
  return fetchJson<FixProposal>(`${BASE}/agents/codefix/proposals/${encodeURIComponent(id)}`);
}

export function applyFix(proposalId: string, confirm: boolean): Promise<ApplyResult> {
  return fetchJson<ApplyResult>(`${BASE}/agents/codefix/apply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ proposal_id: proposalId, confirm }),
  });
}

export function chatTurn(message: string, sessionId?: string | null): Promise<ChatTurn> {
  return fetchJson<ChatTurn>(`${BASE}/agents/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId ?? null }),
  });
}

export function getChatSession(sessionId: string): Promise<ChatSession> {
  return fetchJson<ChatSession>(`${BASE}/agents/chat/${encodeURIComponent(sessionId)}`);
}

export function subscribeRunEvents(
  runId: string,
  onEvent: (event: RunEvent) => void,
): () => void {
  const es = new EventSource(`${BASE}/agents/runs/${encodeURIComponent(runId)}/events`);
  const kinds = ["status_change", "log", "artifact", "approval_request", "error", "done"];
  const handler = (kind: string) => (ev: Event) => {
    const e = ev as MessageEvent<string>;
    let payload: Record<string, unknown> = {};
    try {
      payload = JSON.parse(e.data) as Record<string, unknown>;
    } catch {
      payload = { raw: e.data };
    }
    onEvent({ id: Number(e.lastEventId) || 0, run_id: runId, kind, payload });
  };
  for (const kind of kinds) {
    es.addEventListener(kind, handler(kind));
  }
  return () => es.close();
}
