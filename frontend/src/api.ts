import type {
  DeviceStatus,
  DraftModelInfo,
  PeripheralCategory,
  PeripheralDetail,
  Project,
  ReportSummary,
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
