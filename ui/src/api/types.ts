// Espelha engine/src/job_radar/settings/models.py — manter em sincronia.

export type Modality = "presencial" | "hibrido" | "remoto";
export type ContractType = "estagio" | "clt" | "pj" | "trainee" | "temporario";
export type Seniority = "estagio" | "trainee" | "junior" | "sem_senioridade";
export type Category =
  | "backend" | "software" | "python" | "apis_integracoes" | "fullstack" | "qa" | "rpa_automacao" | "frontend_estagio";
export type AvoidCategory =
  | "infraestrutura" | "redes" | "suporte" | "devops_sre" | "servidores" | "ambientes_corporativos";
export type TechLevel = "basico" | "intermediario" | "avancado";
export type ResumeFocus =
  | "software_geral" | "backend" | "fullstack" | "frontend" | "mobile" | "qa" | "rpa_automacao" | "dados";
export type LangLevel = "basico" | "intermediario" | "avancado" | "fluente" | "nativo";

export interface PersonalData {
  full_name: string; email: string; phone: string; city: string;
  linkedin_url: string; github_url: string; portfolio_url: string;
}
export interface Location { city: string; state: string }

export interface Profile {
  personal: PersonalData;
  headline: string;
  locations: Location[];
  accept_remote_brazil: boolean;
  allow_region_expansion: boolean;
  modalities: Modality[];
  contract_types: ContractType[];
  seniorities: Seniority[];
  max_years_required: number;
  min_salary: number | null;
  priority_categories: Category[];
  avoid_categories: AvoidCategory[];
  search_terms: string[];
  positive_keywords: string[];
  negative_keywords: string[];
}
export interface ProfileOut { profile: Profile; updated_at: string | null }
export interface SearchTermsOut { terms: string[]; from_keywords: string[] }

export interface Experience {
  company: string; role: string; start: string; end: string; description: string; technologies: string[];
}
export interface Education {
  institution: string; course: string;
  degree: "tecnico" | "graduacao" | "tecnologo" | "bacharelado" | "licenciatura" | "pos" | "outro";
  status: "a_iniciar" | "cursando" | "concluido" | "trancado" | "nao_concluido";
  start: string; end_expected: string;
}
export interface Project { name: string; description: string; technologies: string[]; url: string }
export interface Technology { name: string; level: TechLevel }
export interface Language { name: string; level: LangLevel }
export interface ResumeData {
  summary: string;
  experiences: Experience[];
  education: Education[];
  projects: Project[];
  skills: string[];
  technologies: Technology[];
  languages: Language[];
  certifications: string[];
  focus: ResumeFocus[];
  doc_language: "pt" | "en";
}
export interface ResumeIn { name: string; data: ResumeData }
/** Arquivo pronto para enviar, na pasta de dados do app. */
export interface ResumeFile { name: string; path: string; size: number; added_at: string | null; missing: boolean }
export interface ResumeOut extends ResumeIn {
  id: number; is_primary: boolean; created_at: string; updated_at: string; file: ResumeFile | null;
  inferred_focus: ResumeFocus[];
}
/** Currículo indicado para uma vaga (espelha intel/resume_pick.py). */
export interface ResumePick {
  resume_id: number; name: string; file_name: string; file_path: string; reasons: string[]; tie: boolean;
  others: { resume_id: number; name: string }[];
}
/** POST /api/resumes/import: versão nova já gravada + o que conferir. */
export interface ResumeImportOut { resume: ResumeOut; warnings: string[]; found: Record<string, number> }

export interface FitBands { excellent: number; good: number; intermediate: number }
export interface AppSettings {
  per_platform_limit: number;
  min_fit_score: number;
  fit_bands: FitBands;
  rank_weight_fit: number;
  ttl_confirmed_hours: number;
  ttl_probable_hours: number;
  ttl_unconfirmed_hours: number;
  ttl_dead_hours: number;
  requests_per_second_per_host: number;
  max_concurrency_per_source: number;
  max_connections: number;
  auto_search_hours: number;
}

export interface Source {
  id: string; name: string; url: string; tier: number; mode: "auto" | "assisted" | "manual";
  enabled: boolean; implemented: boolean; note: string; last_ok_at: string | null; last_error: string | null;
}

export type Ats =
  | "desconhecido" | "gupy" | "greenhouse" | "lever" | "ashby" | "workday" | "smartrecruiters" | "workable"
  | "site_proprio" | "outro";
export interface CompanyIn { company: string; ats: Ats; board: string; enabled: boolean }
export interface Company extends CompanyIn { id: number; verified_at: string | null; created_at: string }
export interface BoardFound { ats: "greenhouse" | "lever" | "ashby"; board: string; jobs: number }
export interface DiscoverResult {
  company: Company; applied: BoardFound | null; candidate: BoardFound | null; found: BoardFound[]; tried: string[];
  problems: string[];
}
export interface BoardSuggestion { company: string; ats: "greenhouse" | "lever" | "ashby"; board: string; jobs: number }

export interface Status { version: string; db_version: number }

// ---------- busca ----------
export type RunStatus = "running" | "paused" | "stopped" | "done";
export type SourceRunStatus =
  | "aguardando" | "coletando" | "concluida" | "pausada" | "interrompida" | "erro" | "bloqueada";

export interface RunInfo {
  id: number; status: RunStatus; started_at: string; paused_at: string | null; finished_at: string | null;
}
export interface SourceProgress {
  id: string; name: string; is_test: boolean; status: SourceRunStatus; percent: number | null;
  tasks_done: number; tasks_total: number; total_known: boolean; collected: number; unique: number; validated: number;
  approved: number; discarded: number; errors: number; last_error: string | null;
}
export interface SearchTotals {
  collected: number; unique: number; validated: number; discarded: number; errors: number;
  sources_finished: number; sources_total: number;
}
export interface SearchSnapshot {
  version: number; demo: boolean; engine_busy: boolean; available_sources: number; notifications_unread?: number;
  run: RunInfo | null; sources: SourceProgress[]; totals: SearchTotals | null;
}
export interface RunPosting {
  id: number; source_id: string; title: string; company: string; location_raw: string; url: string;
  posted_at: string | null; is_test: number; first_seen_at: string;
}

// ---------- oportunidades (vagas deduplicadas e pontuadas) ----------
export type ActivityState =
  | "ativa_confirmada" | "provavelmente_ativa" | "nao_confirmada" | "expirada" | "link_invalido"
  | "pendente" | "nao_verificada";
export type FitBand = "excelente" | "boa" | "intermediaria" | "baixa";

export interface OpportunitySummary {
  id: number; title: string; company: string; city: string | null; state: string | null;
  modality: Modality | null; location_raw: string; seniority: string | null; contract: string | null;
  category: string | null; fit_score: number | null; fit_band: FitBand | null; reliability_score: number | null;
  activity_state: ActivityState; best_url: string; best_source_id: string; best_source_name: string;
  also_in: string[]; posted_at: string | null; first_found_at: string; is_test: boolean; reason: string | null;
  summary: { gains?: string[]; losses?: string[] }; attention: string[];
  tracking_status: TrackingStatus; applied_at: string | null; resume?: ResumePick | null;
}
export interface RunOpportunities {
  main: OpportunitySummary[]; secondary: OpportunitySummary[]; discarded: OpportunitySummary[];
  handled: OpportunitySummary[]; limit: number; min_fit: number;
}
export interface FitComponent { key: string; label: string; weight: number; points: number; notes: string[] }
export interface FitDetails {
  score: number; band: FitBand; blocked: boolean; blocks: string[];
  category: { main: string; label: string; infra_share: number };
  components: FitComponent[];
  required: { met: string[]; missing: string[] }; differentials: { met: string[]; missing: string[] };
  keywords: { plus: string[]; minus: string[]; points: number }; penalty: number; attention: string[];
}
export interface OpportunityDetail {
  id: number; title: string; company: string; description: string; best_url: string; official_apply_url: string | null;
  location_raw: string; city: string | null; modality: Modality | null; seniority: string | null; contract: string | null;
  years_required: number | null; salary_min: number | null; salary_max: number | null; posted_at: string | null;
  first_found_at: string; is_test: number | boolean; activity_state: ActivityState; activity_evidence: string[];
  last_validated_at: string | null; fit_score: number; fit_details: FitDetails; reliability_score: number;
  reliability_details: { score: number; items: { label: string; points: number }[] };
  sources: { source_id: string; name: string; url: string; first_seen_at: string; last_seen_at: string }[];
  best_source_id: string; state: string | null; category: string | null;
  sections: { responsibilities: string; requirements: string; differentials: string };
  tracking: Tracking; status_history: StatusChange[]; blocked_future: boolean; resume?: ResumePick | null;
}

// ---------- candidaturas (espelha engine/src/job_radar/tracking/models.py) ----------
export type TrackingStatus = "nova" | "enviar" | "enviada" | "sem_interesse" | "arquivada";
export interface Tracking {
  status: TrackingStatus; applied_at: string | null; applied_via_source: string | null; applied_via_name: string | null;
  original_url: string | null; followup_url: string; notes: string; updated_at: string | null;
}
export interface StatusChange { from_status: TrackingStatus; to_status: TrackingStatus; at: string; note: string }
export interface TrackingUpdate {
  status: TrackingStatus; applied_at?: string | null; applied_via_source?: string | null;
  followup_url?: string | null; notes?: string | null;
}
export type BulkAction = "archive" | "discard" | "delete";
export interface TrackingSummary {
  counters: Record<TrackingStatus | "total", number>;
  applied_by_source: { source_id: string; name: string; total: number }[];
  orphan_blocks: number;
}
export interface Option { id: string; name: string }
export interface TrackingOptions { sources: Option[]; categories: Option[]; statuses: Option[] }
export interface HistoryFilters {
  status?: TrackingStatus | ""; source?: string; category?: string; company?: string; title?: string; q?: string;
  date_from?: string; date_to?: string;
}
export interface HistoryRow {
  id: number; title: string; company: string; city: string | null; modality: Modality | null; category: string | null;
  category_label: string | null; seniority: string | null; best_source_id: string; best_source_name: string;
  best_url: string; fit_score: number | null; reliability_score: number | null; activity_state: ActivityState;
  first_found_at: string; posted_at: string | null; is_test: boolean; tracking_status: TrackingStatus;
  applied_at: string | null; applied_via_source: string | null; applied_via_name: string | null; ref_date: string;
}
export interface HistoryPage { items: HistoryRow[]; total: number; limit: number; offset: number }

export const emptyResumeData = (): ResumeData => ({
  summary: "", experiences: [], education: [], projects: [], skills: [], technologies: [], languages: [],
  certifications: [], focus: [], doc_language: "pt",
});

// ---------------------------------------------------------------- modo assistido (espelha api/assisted.py)
export interface AssistedLink { place: string; url: string; key: string; opened_at: string | null }
export interface AssistedRow { term: string; links: AssistedLink[] }
export interface AssistedPlatform {
  id: string; name: string; enabled: boolean; note: string; source_note: string;
  fixed_url: string | null; fixed_key: string | null; fixed_opened_at: string | null; rows: AssistedRow[];
}
export interface AssistedLinks { platforms: AssistedPlatform[]; terms: number; places: string[] }
export interface ImportIn { url: string; title: string; company: string; location: string; description: string }
export interface ImportResult {
  opportunity_id: number; source_id: string; source_name: string; assisted: boolean;
  official: { found: boolean; message: string; source_id: string | null; url: string | null };
  opportunity: OpportunityDetail;
}

// ---------- avisos (sininho) — espelha engine/src/job_radar/db/notify_repo.py ----------
export interface NotificationItem {
  id: number; created_at: string; kind: string; company: string; title: string; body: string;
  opportunity_ids: number[]; read_at: string | null;
}
export interface NotificationsOut { unread: number; items: NotificationItem[] }

// ---------- modo captura — espelha engine/src/job_radar/capture/service.py ----------
export interface CapturePreview {
  score: number; band: string; blocked: boolean; blocks: string[]; category: string;
  required: { met: string[]; missing: string[] }; attention: string[]; reasons: string[];
  known: { opportunity_id: number; status: string; reason: string; score: number | null } | null;
  rejected: string | null; ignored: string | null; source: string | null;
  seniority: string | null; contract: string | null; modality: string | null; city: string | null;
  resume?: ResumePick | null;
}
export interface CaptureState {
  active: boolean; version: number; link: string | null;
  draft: { title: string; company: string; location: string; chars: number } | null;
  preview: CapturePreview | null; counts: { analisadas: number; salvas: number; ignoradas: number };
  clipboard: boolean; saved?: Omit<ImportResult, "opportunity">;
}
