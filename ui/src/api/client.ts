import type {
  AppSettings, AssistedLinks, BoardSuggestion, BulkAction, Company, CompanyIn, DiscoverResult, HistoryFilters, HistoryPage, CaptureState, ImportIn, ImportResult, NotificationsOut, OpportunityDetail, Profile, ProfileOut, ResumeImportOut, ResumeIn, ResumeOut, RunOpportunities, RunPosting, SearchSnapshot, SearchTermsOut, Source, Status, TrackingOptions, TrackingSummary, TrackingUpdate,
} from "./types";

export const TOKEN_HEADER = "X-JobRadar-Token";

interface Bridge { get_token(): Promise<string>; ui_ready(): Promise<boolean> }
declare global {
  interface Window { pywebview?: { api?: Partial<Bridge> } }
}

let tokenPromise: Promise<string> | null = null;

/** Token da sessão: vem da janela (pywebview) ou, no `npm run dev`, de VITE_DEV_TOKEN. */
export function getToken(): Promise<string> {
  if (!tokenPromise) {
    tokenPromise = new Promise<string>((resolve) => {
      const fromBridge = () => {
        const fn = window.pywebview?.api?.get_token;
        if (!fn) return false;
        fn().then(resolve);
        return true;
      };
      if (fromBridge()) return;
      const dev = import.meta.env.VITE_DEV_TOKEN as string | undefined;
      if (dev) return resolve(dev);
      window.addEventListener("pywebviewready", () => void fromBridge(), { once: true });
    });
  }
  return tokenPromise;
}

export function resetTokenForTests() {
  tokenPromise = null;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Converte erros da API (incluindo 422 do pydantic) em texto legível. */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const where = (d.loc ?? []).filter((p) => p !== "body").join(" › ");
        const msg = (d.msg ?? "inválido").replace(/^Value error, /, "");
        return where ? `${where}: ${msg}` : msg;
      })
      .join("\n");
  }
  if (status === 0) return "Não foi possível falar com o núcleo do Job Radar.";
  return `Erro ${status}.`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const token = await getToken();
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: { [TOKEN_HEADER]: token, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, errorMessage(0, null));
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, errorMessage(res.status, data));
  return data as T;
}

export const api = {
  status: () => request<Status>("GET", "/status"),
  getProfile: () => request<ProfileOut>("GET", "/profile"),
  putProfile: (p: Profile) => request<{ updated_at: string }>("PUT", "/profile", p),
  profileSuggestions: () => request<{ search_terms: string[] }>("GET", "/profile/suggestions"),
  previewSearchTerms: (p: Profile) => request<SearchTermsOut>("POST", "/profile/search-terms", p),
  notifications: () => request<NotificationsOut>("GET", "/notifications"),
  captureState: () => request<CaptureState>("GET", "/capture/state"),
  captureStart: () => request<CaptureState>("POST", "/capture/start"),
  captureStop: () => request<CaptureState>("POST", "/capture/stop"),
  captureWindow: () => request<{ opened: boolean }>("POST", "/capture/window"),
  captureText: (text: string) => request<CaptureState>("POST", "/capture/text", { text }),
  captureEdit: (d: { title: string; company: string; location: string }) =>
    request<CaptureState>("POST", "/capture/edit", d),
  captureIgnore: () => request<CaptureState>("POST", "/capture/ignore"),
  captureSave: (d: { title: string; company: string; location: string; url?: string | null }) =>
    request<CaptureState>("POST", "/capture/save", d),
  markNotificationsRead: (ids: number[] | null) => request<{ unread: number }>("POST", "/notifications/read", { ids }),
  clearReadNotifications: () => request<{ deleted: number }>("DELETE", "/notifications/read"),
  listResumes: () => request<ResumeOut[]>("GET", "/resumes"),
  createResume: (r: ResumeIn) => request<ResumeOut>("POST", "/resumes", r),
  importResume: (filename: string, contentB64: string) =>
    request<ResumeImportOut>("POST", "/resumes/import", { filename, content_b64: contentB64 }),
  updateResume: (id: number, r: ResumeIn) => request<ResumeOut>("PUT", `/resumes/${id}`, r),
  setPrimaryResume: (id: number) => request<void>("POST", `/resumes/${id}/primary`),
  attachResumeFile: (id: number, filename: string, contentB64: string) =>
    request<ResumeOut>("PUT", `/resumes/${id}/file`, { filename, content_b64: contentB64 }),
  renameResumeFile: (id: number, filename: string) => request<ResumeOut>("POST", `/resumes/${id}/file/name`, { filename }),
  removeResumeFile: (id: number) => request<ResumeOut>("DELETE", `/resumes/${id}/file`),
  showResumeFile: (id: number) => request<{ shown: boolean }>("POST", `/resumes/${id}/file/show`),
  deleteResume: (id: number) => request<void>("DELETE", `/resumes/${id}`),
  getSettings: () => request<AppSettings>("GET", "/settings"),
  putSettings: (s: AppSettings) => request<AppSettings>("PUT", "/settings", s),
  listSources: () => request<Source[]>("GET", "/sources"),
  setSourceEnabled: (id: string, enabled: boolean) => request<void>("PATCH", `/sources/${id}`, { enabled }),
  listCompanies: () => request<Company[]>("GET", "/companies"),
  createCompany: (c: CompanyIn) => request<Company>("POST", "/companies", c),
  updateCompany: (id: number, c: CompanyIn) => request<Company>("PUT", `/companies/${id}`, c),
  deleteCompany: (id: number) => request<void>("DELETE", `/companies/${id}`),
  discoverBoard: (id: number) => request<DiscoverResult>("POST", `/companies/${id}/discover`),
  verifyBoard: (id: number) => request<{ company: Company; jobs: number }>("POST", `/companies/${id}/verify`),
  boardSuggestions: () => request<BoardSuggestion[]>("GET", "/companies/suggestions"),
  assistedLinks: () => request<AssistedLinks>("GET", "/assisted/links"),
  assistedOpened: (key: string) => request<{ key: string; opened_at: string }>("POST", "/assisted/opened", { key }),
  importJob: (body: ImportIn) => request<ImportResult>("POST", "/assisted/import", body),
  uiReady: () => window.pywebview?.api?.ui_ready?.(),
  searchState: () => request<SearchSnapshot>("GET", "/search/state"),
  searchStart: () => request<SearchSnapshot>("POST", "/search/start"),
  searchPause: () => request<SearchSnapshot>("POST", "/search/pause"),
  searchResume: () => request<SearchSnapshot>("POST", "/search/resume"),
  searchStop: () => request<SearchSnapshot>("POST", "/search/stop"),
  searchClear: (runId: number) => request<SearchSnapshot>("DELETE", `/search/runs/${runId}`),
  runPostings: (runId: number, limit = 200) => request<RunPosting[]>("GET", `/search/runs/${runId}/postings?limit=${limit}`),
  runOpportunities: (runId: number) => request<RunOpportunities>("GET", `/search/runs/${runId}/opportunities`),
  opportunity: (id: number) => request<OpportunityDetail>("GET", `/opportunities/${id}`),
  revalidate: (id: number) => request<OpportunityDetail>("POST", `/opportunities/${id}/revalidate`),
  updateTracking: (id: number, body: TrackingUpdate) =>
    request<OpportunityDetail>("PUT", `/opportunities/${id}/tracking`, body),
  deleteOpportunity: (id: number, blockFuture: boolean) =>
    request<{ deleted: number }>("DELETE", `/opportunities/${id}?block_future=${blockFuture}`),
  bulk: (ids: number[], action: BulkAction, blockFuture = true) =>
    request<{ updated?: number; deleted?: number }>("POST", "/opportunities/bulk", { ids, action, block_future: blockFuture }),
  trackingSummary: () => request<TrackingSummary>("GET", "/tracking/summary"),
  trackingOptions: () => request<TrackingOptions>("GET", "/tracking/options"),
  history: (f: HistoryFilters, limit: number, offset: number) =>
    request<HistoryPage>("GET", `/tracking/opportunities?${historyQuery(f, limit, offset)}`),
  clearOrphanBlocks: () => request<{ cleared: number }>("DELETE", "/tracking/orphan-blocks"),
};

/** Monta a query do histórico só com os filtros preenchidos. */
export function historyQuery(f: HistoryFilters, limit: number, offset: number): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (typeof v === "string" && v.trim()) p.set(k, v.trim());
  p.set("limit", String(limit));
  p.set("offset", String(offset));
  return p.toString();
}

/** Progresso ao vivo (SSE). Reconecta sozinho. Devolve a função que fecha a conexão. */
export function subscribeSearch(onSnapshot: (s: SearchSnapshot) => void, onConnection?: (ok: boolean) => void): () => void {
  let source: EventSource | null = null;
  let closed = false;
  void getToken().then((token) => {
    if (closed) return;
    source = new EventSource(`/api/search/events?token=${encodeURIComponent(token)}`);
    source.onmessage = (ev) => onSnapshot(JSON.parse(ev.data) as SearchSnapshot);
    source.onopen = () => onConnection?.(true);
    source.onerror = () => onConnection?.(false);
  });
  return () => {
    closed = true;
    source?.close();
  };
}
