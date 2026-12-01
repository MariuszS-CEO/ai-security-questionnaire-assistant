import type {
  Answer,
  AuditEvent,
  Dashboard,
  DocType,
  DocumentInfo,
  EngineInfo,
  Me,
  QuestionnaireDetail,
  QuestionnaireSummary,
} from "./types";

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const TOKEN_KEY = "asqa.token";

// The API token lives in sessionStorage only: it is cleared when the tab closes.
export const tokenStore = {
  get: (): string => sessionStorage.getItem(TOKEN_KEY) ?? "",
  set: (t: string) => sessionStorage.setItem(TOKEN_KEY, t.trim()),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  me: () => request<Me>("/api/v1/me"),
  engine: () => request<EngineInfo>("/api/v1/engine"),
  dashboard: () => request<Dashboard>("/api/v1/dashboard"),

  documents: () => request<DocumentInfo[]>("/api/v1/documents"),
  uploadDocument: (file: File, docType: DocType, title?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("doc_type", docType);
    if (title) fd.append("title", title);
    return request<{ document: DocumentInfo; created: boolean }>("/api/v1/documents", { method: "POST", body: fd });
  },
  deleteDocument: (id: string) => request<void>(`/api/v1/documents/${id}`, { method: "DELETE" }),

  questionnaires: () => request<QuestionnaireSummary[]>("/api/v1/questionnaires"),
  questionnaire: (id: string) => request<QuestionnaireDetail>(`/api/v1/questionnaires/${id}`),
  uploadQuestionnaire: (file: File, name?: string, customer?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (name) fd.append("name", name);
    if (customer) fd.append("customer", customer);
    return request<QuestionnaireSummary>("/api/v1/questionnaires", { method: "POST", body: fd });
  },
  generate: (id: string, regenerate = false) =>
    request<{ generated: number; skipped_locked: number; insufficient: number; engine: string }>(
      `/api/v1/questionnaires/${id}/generate`,
      { method: "POST", body: JSON.stringify({ regenerate }) },
    ),
  bulkTransition: (id: string, toStatus: string, note?: string) =>
    request<{ updated: string[]; skipped: Record<string, string> }>(`/api/v1/questionnaires/${id}/transition`, {
      method: "POST",
      body: JSON.stringify({ to_status: toStatus, note }),
    }),

  editAnswer: (id: string, text: string) =>
    request<Answer>(`/api/v1/answers/${id}`, { method: "PATCH", body: JSON.stringify({ answer_text: text }) }),
  transition: (id: string, toStatus: string, note?: string) =>
    request<Answer>(`/api/v1/answers/${id}/transition`, {
      method: "POST",
      body: JSON.stringify({ to_status: toStatus, note: note || null }),
    }),
  answerAudit: (id: string) => request<AuditEvent[]>(`/api/v1/answers/${id}/audit`),

  async exportXlsx(id: string, mode: "draft" | "final"): Promise<void> {
    const res = await fetch(`${BASE}/api/v1/questionnaires/${id}/export?mode=${mode}`, {
      headers: { Authorization: `Bearer ${tokenStore.get()}` },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: res.statusText }));
      throw new ApiError(res.status, body.detail ?? res.statusText);
    }
    const blob = await res.blob();
    const disposition = res.headers.get("Content-Disposition") ?? "";
    const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? `questionnaire_${mode}.xlsx`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    URL.revokeObjectURL(url);
  },
};
