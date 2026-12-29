import type { AIResponse, BibliometricsData, EntityItem, EntityType, SearchScope, User, Work } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE || "";

export function getToken(): string | null {
  return localStorage.getItem("lri_token");
}

export function setToken(token: string | null): void {
  if (token) localStorage.setItem("lri_token", token);
  else localStorage.removeItem("lri_token");
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    const errBody = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(errBody.detail || `Request failed (${resp.status})`);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string; service: string; version: string }>("/api/v1/health"),

  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  register: (email: string, full_name: string, password: string, organization = "Lakshmi Biosciences") =>
    request<{ access_token: string; user: User }>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, full_name, password, organization }),
    }),

  logout: () => request<{ logged_out: boolean }>("/api/v1/auth/logout", { method: "POST" }),

  forgotPassword: (email: string) =>
    request<{ message: string; dev_reset_code?: string }>("/api/v1/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  resetPassword: (email: string, reset_code: string, new_password: string) =>
    request<{ reset: boolean; message: string }>("/api/v1/auth/reset-password", {
      method: "POST",
      body: JSON.stringify({ email, reset_code, new_password }),
    }),

  me: () => request<User>("/api/v1/auth/me"),

  searchWorks: (
    params: {
      q?: string;
      scope?: SearchScope;
      sort?: string;
      page?: number;
      per_page?: number;
      year_from?: string;
      year_to?: string;
      is_oa?: string;
      has_fulltext?: string;
      work_type?: string;
      min_citations?: string;
      country_code?: string;
      language?: string;
      author_id?: string;
      source_id?: string;
      institution_id?: string;
      topic_id?: string;
    },
    signal?: AbortSignal
  ) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "") sp.set(k, String(v));
    });
    return request<{
      total: number;
      page: number;
      per_page: number;
      latency_ms?: number;
      ranking_mode?: string;
      expanded_synonyms?: string[];
      did_you_mean?: string | null;
      related_queries?: string[];
      cached: boolean;
      results: Work[];
    }>(`/api/v1/discovery/works?${sp.toString()}`, { signal });
  },

  getWorkDetail: (id: string) =>
    request<{ work: Work; citing_works: Work[]; citing_total: number }>(`/api/v1/discovery/works/${encodeURIComponent(id)}`),

  autocomplete: (q: string, signal?: AbortSignal) =>
    request<{ results: { id: string; display_name: string; entity_type: string; hint?: string; cited_by_count: number }[] }>(
      `/api/v1/discovery/autocomplete?q=${encodeURIComponent(q)}`,
      { signal }
    ),

  getSuggestions: () =>
    request<{ recent_queries: string[]; trending_topics: string[] }>("/api/v1/discovery/suggestions"),

  getSearchAnalytics: () =>
    request<{ total_queries: number; zero_result_queries: number; avg_latency_ms: number; indexed_works_count: number }>(
      "/api/v1/discovery/search/analytics"
    ),

  downloadWithAuth: async (path: string, filename: string) => {
    const headers = new Headers();
    const token = getToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const resp = await fetch(`${API_BASE}${path}`, { headers });
    if (!resp.ok) throw new Error(`Export failed (${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  searchEntities: (entityType: EntityType, q = "", page = 1) =>
    request<{ total: number; page: number; per_page: number; results: EntityItem[] }>(
      `/api/v1/discovery/entities/${entityType}?q=${encodeURIComponent(q)}&page=${page}&per_page=18`
    ),

  getEntityDetail: (entityType: EntityType, id: string) =>
    request<{ entity: EntityItem; top_works: Work[]; works_total: number }>(
      `/api/v1/discovery/entities/${entityType}/${encodeURIComponent(id)}`
    ),

  federatedSearch: (q: string, providers: string[]) =>
    request<{
      raw_count: number;
      deduplicated_count: number;
      duplicates_removed: number;
      provider_status: Record<string, { status: string; count: number; error?: string }>;
      results: Work[];
    }>(`/api/v1/discovery/federated?q=${encodeURIComponent(q)}&providers=${encodeURIComponent(providers.join(","))}&per_provider=8`),

  getBibliometrics: (q: string, year_from?: string, year_to?: string) => {
    const sp = new URLSearchParams({ q, sample_size: "40" });
    if (year_from) sp.set("year_from", year_from);
    if (year_to) sp.set("year_to", year_to);
    return request<BibliometricsData>(`/api/v1/analytics/bibliometrics?${sp.toString()}`);
  },

  askAI: (question: string, mode: "qa" | "trends" | "gaps" | "topics" = "qa") =>
    request<AIResponse>("/api/v1/ai/ask", {
      method: "POST",
      body: JSON.stringify({ question, mode, max_sources: 8 }),
    }),

  analyzeAbstract: (workId: string) =>
    request<{ title: string; analysis: Record<string, unknown>; epistemic_notice: string }>("/api/v1/ai/analyze-abstract", {
      method: "POST",
      body: JSON.stringify({ work_id: workId }),
    }),

  listCollections: () => request<{ results: { id: number; name: string; description: string; paper_count: number }[] }>("/api/v1/collections"),

  createCollection: (name: string, description = "") =>
    request<{ id: number; name: string }>("/api/v1/collections", { method: "POST", body: JSON.stringify({ name, description }) }),

  listSavedPapers: () => request<{ results: any[] }>("/api/v1/saved-papers"),

  savePaper: (work: Work, collection_id?: number | null) =>
    request<{ id: number; work_id: string }>("/api/v1/saved-papers", {
      method: "POST",
      body: JSON.stringify({
        work_id: work.id,
        doi: work.doi,
        title: work.title,
        publication_year: work.publication_year,
        authors: work.authors.map((a) => a.display_name),
        source_name: work.source?.display_name,
        cited_by_count: work.cited_by_count,
        is_oa: work.is_oa,
        oa_url: work.oa_url,
        provider: work.provenance?.provider || "openalex",
        collection_id: collection_id || null,
      }),
    }),

  deleteSavedPaper: (id: number) => request<{ deleted: boolean }>(`/api/v1/saved-papers/${id}`, { method: "DELETE" }),

  getHistory: () => request<{ results: any[] }>("/api/v1/history"),

  listAlerts: () => request<{ results: any[] }>("/api/v1/alerts"),

  createAlert: (name: string, query_text: string, frequency = "weekly") =>
    request<{ id: number }>("/api/v1/alerts", { method: "POST", body: JSON.stringify({ name, query_text, frequency }) }),

  runAlert: (id: number) => request<{ total: number; latest_works: Work[] }>(`/api/v1/alerts/${id}/run`, { method: "POST" }),

  deleteAlert: (id: number) => request<{ deleted: boolean }>(`/api/v1/alerts/${id}`, { method: "DELETE" }),

  listReviews: () => request<{ results: any[] }>("/api/v1/reviews/projects"),

  createReview: (payload: { title: string; research_question: string; inclusion_criteria?: string; exclusion_criteria?: string }) =>
    request<{ id: number; title: string }>("/api/v1/reviews/projects", { method: "POST", body: JSON.stringify(payload) }),

  getReview: (id: number) => request<{ project: any; prisma: any; records: any[] }>(`/api/v1/reviews/projects/${id}`),

  importReviewRecords: (id: number, query: string, providers: string[]) =>
    request<{ imported_unique: number; marked_duplicates: number }>(`/api/v1/reviews/projects/${id}/import`, {
      method: "POST",
      body: JSON.stringify({ query, providers, per_provider: 8 }),
    }),

  screenRecord: (recordId: number, stage: "title_abstract" | "full_text", decision: "include" | "exclude" | "maybe", reason = "") =>
    request(`/api/v1/reviews/records/${recordId}/screen`, {
      method: "POST",
      body: JSON.stringify({ stage, decision, reason }),
    }),

  updateExtraction: (recordId: number, payload: { study_design: string; sample_size: string; key_outcome: string; risk_of_bias: string }) =>
    request(`/api/v1/reviews/records/${recordId}/extraction`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
