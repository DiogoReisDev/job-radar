import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { OpportunitySummary, RunOpportunities } from "../api/types";
import { OpportunitySheet } from "../components/OpportunitySheet";
import { ACTIVITY, CONTRACT, FIT_BAND, MODALITY, SENIORITY_ANY, TRACKING_STATUS, formatDateTime } from "../labels";

type Tab = "main" | "secondary" | "discarded" | "handled";
const TAB_LABEL: Record<Tab, string> = {
  main: "Principais", secondary: "Fila secundária", discarded: "Descartadas", handled: "Já tratadas",
};
const TAB_HELP: Record<Tab, string> = {
  main: "As melhores vagas, ordenadas por compatibilidade × 0,7 + confiabilidade × 0,3, até o limite de cada plataforma.",
  secondary: "Vagas que não entraram na lista principal, cada uma com o motivo.",
  discarded: "Vagas expiradas ou com link inválido. Ficam no histórico, mas fora das listas.",
  handled: "Vagas em que você já se candidatou, arquivou ou marcou sem interesse. Saem das listas, mas ficam no histórico (tela Candidaturas).",
};

/** Vagas deduplicadas e pontuadas da execução. Recarrega quando o progresso muda. */
export function Opportunities({ runId, version }: { runId: number; version: string }) {
  const [data, setData] = useState<RunOpportunities | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("main");
  const [open, setOpen] = useState<number | null>(null);
  const timer = useRef<number | null>(null);
  const [local, setLocal] = useState(0);

  useEffect(() => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      api.runOpportunities(runId).then((d) => { setData(d); setError(null); }).catch((e) => setError(e.message));
    }, 700);
    return () => { if (timer.current) window.clearTimeout(timer.current); };
  }, [runId, version, local]);
  const changed = () => setLocal((n) => n + 1);
  const [notice, setNotice] = useState<string | null>(null);

  // A vaga aberta saiu desta aba (ex.: "Já me candidatei"): fecha a ficha e diz para onde ela foi.
  useEffect(() => {
    if (!data || open === null || data[tab].some((o) => o.id === open)) return;
    const dest = (Object.keys(TAB_LABEL) as Tab[]).find((t) => data[t].some((o) => o.id === open));
    const o = dest && data[dest].find((x) => x.id === open);
    setNotice(o ? `"${o.title}" foi para "${TAB_LABEL[dest]}" (${TRACKING_STATUS[o.tracking_status]}).`
      : "A vaga foi excluída do histórico.");
    setOpen(null);
  }, [data, open, tab]);

  if (error) return <section className="card"><p className="error" role="alert">{error}</p></section>;
  if (!data) return <section className="card"><p className="muted">Carregando vagas…</p></section>;

  const rows = data[tab];
  return (
    <section className="card">
      <h2>Vagas</h2>
      <div className="tabs" role="tablist">
        {(Object.keys(TAB_LABEL) as Tab[]).map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "tab active" : "tab"}
            onClick={() => { setTab(t); setOpen(null); setNotice(null); }}>
            {TAB_LABEL[t]} ({data[t].length})
          </button>
        ))}
      </div>
      <p className="muted small">
        {TAB_HELP[tab]}
        {tab === "main" && ` Limite: ${data.limit} por plataforma · mínimo de compatibilidade: ${data.min_fit}.`}
      </p>
      {notice && <p className="ok" role="status">{notice}</p>}
      {rows.length === 0 ? <p className="muted">Nenhuma vaga aqui.</p> : tab === "main"
        ? <Grouped rows={rows} limit={data.limit} open={open} setOpen={setOpen} changed={changed} />
        : <ul className="opp-list">
          {rows.map((o) => <OppItem key={o.id} o={o} open={open} setOpen={setOpen} changed={changed} />)}
        </ul>}
    </section>
  );
}

interface ItemProps { open: number | null; setOpen: (id: number | null) => void; changed: () => void }

function Grouped({ rows, limit, ...rest }: { rows: OpportunitySummary[]; limit: number } & ItemProps) {
  const groups = new Map<string, OpportunitySummary[]>();
  for (const o of rows) groups.set(o.best_source_name, [...(groups.get(o.best_source_name) ?? []), o]);
  return (
    <>
      {[...groups.entries()].map(([name, list]) => (
        <div key={name} className="opp-group">
          <h3>{name} <span className="muted small">({list.length} de até {limit})</span></h3>
          <ul className="opp-list">{list.map((o) => <OppItem key={o.id} o={o} {...rest} />)}</ul>
        </div>
      ))}
    </>
  );
}

function place(o: { modality: string | null; city: string | null; location_raw: string }): string {
  const mod = o.modality ? MODALITY[o.modality as keyof typeof MODALITY] : null;
  if (o.modality === "remoto") return "Remota";
  const city = o.city ?? (o.location_raw || null);
  return [mod, city].filter(Boolean).join(" · ") || "Local não informado";
}

function OppItem({ o, open, setOpen, changed }: { o: OpportunitySummary } & ItemProps) {
  const isOpen = open === o.id;
  const meta = [
    o.company || "Empresa não informada", place(o),
    o.seniority ? SENIORITY_ANY[o.seniority] ?? o.seniority : null,
    o.contract ? CONTRACT[o.contract as keyof typeof CONTRACT] ?? o.contract : null, o.category,
  ].filter(Boolean).join(" · ");
  return (
    <li className="opp">
      <div className="opp-head">
        <div className="opp-title">
          {o.is_test && <span className="badge test">TESTE</span>}{" "}
          {o.is_test ? <strong>{o.title}</strong>
            : <a href={o.best_url} target="_blank" rel="noreferrer"><strong>{o.title}</strong></a>}
          <div className="muted small">{meta}</div>
        </div>
        <div className="opp-scores">
          <span className={`score fit-${o.fit_band ?? "baixa"}`} title="Compatibilidade com seu perfil">
            {o.fit_score ?? "—"}<small>compat.{o.fit_band ? ` · ${FIT_BAND[o.fit_band]}` : ""}</small>
          </span>
          <span className="score rel" title="Confiabilidade do anúncio">
            {o.reliability_score ?? "—"}<small>confiab.</small>
          </span>
        </div>
      </div>
      <div className="opp-tags">
        {o.tracking_status !== "nova" && (
          <span className={`badge st-${o.tracking_status}`}>{TRACKING_STATUS[o.tracking_status]}</span>
        )}
        <span className={`badge act-${o.activity_state}`}>{ACTIVITY[o.activity_state]}</span>
        <span className="muted small">
          em {o.best_source_name}{o.also_in.length > 0 && ` · também em: ${o.also_in.join(", ")}`}
          {o.posted_at ? ` · publicada ${formatDateTime(o.posted_at)}` : " · sem data de publicação"}
        </span>
      </div>
      {o.resume && (
        <p className="small resume-line" title={o.resume.reasons.join(" ")}>
          📄 Enviar: <strong>{o.resume.file_name}</strong>
        </p>
      )}
      {o.reason && <p className="small reason">{o.reason}</p>}
      {o.attention.length > 0 && <ul className="small attention">{o.attention.map((a) => <li key={a}>{a}</li>)}</ul>}
      <button type="button" className="link" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : o.id)}>
        {isOpen ? "Fechar ficha" : "Ficha, nota e candidatura"}
      </button>
      {isOpen && <OpportunitySheet id={o.id} onChanged={changed} onDeleted={() => setOpen(null)} />}
    </li>
  );
}
