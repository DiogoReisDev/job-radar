// Rótulos em português para os valores internos.

export const MODALITY = { presencial: "Presencial", hibrido: "Híbrido", remoto: "Remoto" } as const;
export const CONTRACT = { estagio: "Estágio", clt: "CLT", pj: "PJ", trainee: "Trainee", temporario: "Temporário" } as const;
export const SENIORITY = {
  estagio: "Estágio", trainee: "Trainee", junior: "Júnior", sem_senioridade: "Sem senioridade explícita",
} as const;
export const CATEGORY = {
  backend: "Backend", software: "Desenvolvimento de software", python: "Python",
  apis_integracoes: "APIs e integrações", fullstack: "Full stack", qa: "QA e testes",
  rpa_automacao: "RPA e automação", frontend_estagio: "Frontend (só estágio)",
} as const;
export const AVOID = {
  infraestrutura: "Infraestrutura de TI", redes: "Redes", suporte: "Suporte / help desk",
  devops_sre: "DevOps / SRE", servidores: "Administração de servidores",
  ambientes_corporativos: "Ambientes corporativos",
} as const;
export const TECH_LEVEL = { basico: "Básico", intermediario: "Intermediário", avancado: "Avançado" } as const;
export const LANG_LEVEL = {
  basico: "Básico", intermediario: "Intermediário", avancado: "Avançado", fluente: "Fluente", nativo: "Nativo",
} as const;
export const DEGREE = {
  graduacao: "Graduação (faculdade)",
  bacharelado: "Graduação — Bacharelado",
  tecnologo: "Graduação — Tecnólogo",
  licenciatura: "Graduação — Licenciatura",
  tecnico: "Técnico (nível médio)",
  pos: "Pós-graduação / MBA",
  outro: "Outro",
} as const;
export const EDU_STATUS = {
  a_iniciar: "Início previsto", cursando: "Cursando", concluido: "Concluído", trancado: "Trancado",
  nao_concluido: "Não concluído",
} as const;
export const RESUME_FOCUS = {
  software_geral: "Desenvolvimento de software", backend: "Backend", fullstack: "Full stack", frontend: "Frontend",
  mobile: "Mobile", qa: "QA e testes", rpa_automacao: "RPA e automação", dados: "Dados",
} as const;
export const DOC_LANGUAGE = { pt: "Português", en: "Inglês" } as const;
export const SOURCE_MODE = { auto: "Automático", assisted: "Assistido", manual: "Manual" } as const;
export const ATS = {
  desconhecido: "Ainda não identificado", gupy: "Gupy", greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby",
  workday: "Workday", smartrecruiters: "SmartRecruiters", workable: "Workable", site_proprio: "Site próprio",
  outro: "Outro",
} as const;

export const ACTIVITY = {
  ativa_confirmada: "Ativa (confirmada)", provavelmente_ativa: "Provavelmente ativa", nao_confirmada: "Não confirmada",
  expirada: "Expirada", link_invalido: "Link inválido", pendente: "Validando…", nao_verificada: "Não verificada",
} as const;
export const FIT_BAND = { excelente: "Excelente", boa: "Boa", intermediaria: "Intermediária", baixa: "Baixa" } as const;
export const SENIORITY_ANY: Record<string, string> = {
  estagio: "Estágio", trainee: "Trainee", junior: "Júnior", pleno: "Pleno", senior_plus: "Sênior+",
};

export const TRACKING_STATUS = {
  nova: "Nova", enviar: "Enviar candidatura", enviada: "Candidatura enviada", sem_interesse: "Não tenho interesse",
  arquivada: "Arquivada",
} as const;

/** "AAAA-MM-DDTHH:MM" no horário local, para <input type="datetime-local">. */
export function toLocalInput(iso: string | null | undefined): string {
  const d = iso ? new Date(iso) : new Date();
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function formatMoney(min: number | null, max: number | null): string {
  const f = (v: number) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
  if (min && max) return min === max ? f(min) : `${f(min)} a ${f(max)}`;
  if (min) return `a partir de ${f(min)}`;
  if (max) return `até ${f(max)}`;
  return "Não informada";
}

export const ATS_API = ["greenhouse", "lever", "ashby"] as const;

/** Página pública do quadro de vagas, para conferir no navegador. */
export function boardUrl(ats: string, board: string): string | null {
  const b = encodeURIComponent(board.trim());
  if (!b) return null;
  if (ats === "greenhouse") return `https://job-boards.greenhouse.io/${b}`;
  if (ats === "lever") return `https://jobs.lever.co/${b}`;
  if (ats === "ashby") return `https://jobs.ashbyhq.com/${b}`;
  return null;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}
