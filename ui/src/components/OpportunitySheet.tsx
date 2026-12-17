import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { OpportunityDetail, TrackingStatus, TrackingUpdate } from "../api/types";
import { ResumePick } from "./ResumePick";
import {
  ACTIVITY, CONTRACT, FIT_BAND, MODALITY, SENIORITY_ANY, TRACKING_STATUS, formatDateTime, formatMoney, toLocalInput,
} from "../labels";

const MAX_NOTES = 5000;

/**
 * Ficha da vaga: dados, acompanhamento da candidatura (status, data e hora, plataforma, link de
 * acompanhamento, observações, histórico), notas com motivos e exclusão. O app nunca se candidata:
 * "Já me candidatei" só registra o que o usuário fez no site da vaga.
 */
export function OpportunitySheet({ id, onChanged, onDeleted }: {
  id: number; onChanged?: () => void; onDeleted?: () => void;
}) {
  const [d, setD] = useState<OpportunityDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.opportunity(id).then(setD).catch((e) => setError((e as Error).message)); }, [id]);

  const run = async (fn: () => Promise<OpportunityDetail>) => {
    setBusy(true);
    setError(null);
    try {
      setD(await fn());
      onChanged?.();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  if (!d) return error ? <p className="error" role="alert">{error}</p> : <p className="muted small">Carregando…</p>;
  const test = Boolean(d.is_test);
  return (
    <div className="opp-detail sheet">
      {error && <p className="error" role="alert">{error}</p>}
      <Facts d={d} />
      <ResumePick pick={d.resume} />
      <TrackingPanel d={d} busy={busy}
        update={(body) => run(() => api.updateTracking(d.id, body))} />
      <DeleteBox id={d.id} onDeleted={() => { onChanged?.(); onDeleted?.(); }} />
      <Scores d={d} busy={busy} revalidate={test ? null : () => run(() => api.revalidate(d.id))} />
      <Requirements d={d} />
    </div>
  );
}

function Facts({ d }: { d: OpportunityDetail }) {
  const test = Boolean(d.is_test);
  const origin = d.sources.find((s) => s.source_id === d.best_source_id)?.name ?? d.best_source_id;
  const link = (url: string | null) => !url ? "—" : test ? <span className="muted">{url} (TESTE, sem acesso)</span>
    : <a href={url} target="_blank" rel="noreferrer">{url}</a>;
  const rows: [string, React.ReactNode][] = [
    ["Empresa", d.company || "Não informada"],
    ["Cargo", d.title],
    ["Localização", d.location_raw || [d.city, d.state].filter(Boolean).join(" - ") || "Não informada"],
    ["Modalidade", d.modality ? MODALITY[d.modality] : "Não informada"],
    ["Senioridade", d.seniority ? SENIORITY_ANY[d.seniority] ?? d.seniority : "Não informada"],
    ["Contrato", d.contract ? CONTRACT[d.contract as keyof typeof CONTRACT] ?? d.contract : "Não informado"],
    ["Faixa salarial", formatMoney(d.salary_min, d.salary_max)],
    ["Publicada em", d.posted_at ? formatDateTime(d.posted_at) : "Sem data de publicação"],
    ["Encontrada em", formatDateTime(d.first_found_at)],
    ["Plataforma de origem", origin],
    ["Link original", link(d.best_url)],
    ["Link oficial de candidatura", link(d.official_apply_url)],
    ["Atividade", `${ACTIVITY[d.activity_state]} · ${d.last_validated_at
      ? `verificada em ${formatDateTime(d.last_validated_at)}` : "ainda não verificada"}`],
  ];
  return (
    <dl className="facts">
      {rows.map(([k, v]) => (<div key={k}><dt>{k}</dt><dd>{v}</dd></div>))}
    </dl>
  );
}

function TrackingPanel({ d, busy, update }: {
  d: OpportunityDetail; busy: boolean; update: (b: TrackingUpdate) => Promise<boolean>;
}) {
  const t = d.tracking;
  const [applying, setApplying] = useState(false);
  const [appliedAt, setAppliedAt] = useState("");
  const [source, setSource] = useState("");
  const [followup, setFollowup] = useState(t.followup_url);
  const [notes, setNotes] = useState(t.notes);

  useEffect(() => { setFollowup(t.followup_url); setNotes(t.notes); }, [t.followup_url, t.notes]);

  const startApply = () => {
    setAppliedAt(toLocalInput(t.applied_at));
    setSource(t.applied_via_source ?? d.best_source_id);
    setApplying(true);
  };
  const setStatus = (status: TrackingStatus) => { setApplying(false); void update({ status }); };
  const saveApplied = async () => {
    if (await update({ status: "enviada", applied_at: appliedAt || null, applied_via_source: source || null,
      followup_url: followup, notes })) setApplying(false);
  };
  const saveNotes = () => void update({ status: t.status, followup_url: followup, notes });

  const platforms = [...new Map([...d.sources.map((s) => [s.source_id, s.name] as const),
    ...(t.applied_via_source ? [[t.applied_via_source, t.applied_via_name ?? t.applied_via_source] as const] : [])]).entries()];
  const dirty = followup !== t.followup_url || notes !== t.notes;
  const last = d.status_history[d.status_history.length - 1];

  return (
    <section className="tracking" aria-label="Acompanhamento da candidatura">
      <h4>
        Acompanhamento: <span className={`badge st-${t.status}`}>{TRACKING_STATUS[t.status]}</span>
        {last && <span className="muted small"> desde {formatDateTime(last.at)}</span>}
      </h4>
      {t.status === "enviada" && (
        <p className="small">
          Candidatura enviada em <strong>{formatDateTime(t.applied_at)}</strong>
          {t.applied_via_name && <> por <strong>{t.applied_via_name}</strong></>}.
        </p>
      )}
      {t.status === "sem_interesse" && (
        <p className="muted small">
          Esta vaga não volta nas próximas buscas, mesmo se for publicada de novo com outro link
          {d.blocked_future ? "." : " (bloqueio liberado)."}
        </p>
      )}
      <div className="actions">
        {!Boolean(d.is_test) && (
          <a className="button" href={d.official_apply_url || d.best_url} target="_blank" rel="noreferrer">Abrir anúncio</a>
        )}
        {t.status !== "enviar" && t.status !== "enviada" && (
          <button type="button" disabled={busy} onClick={() => setStatus("enviar")}>Marcar para enviar</button>
        )}
        <button type="button" disabled={busy} className="primary" onClick={startApply}>
          {t.status === "enviada" ? "Editar candidatura" : "Já me candidatei"}
        </button>
        {t.status !== "sem_interesse" && (
          <button type="button" disabled={busy} onClick={() => setStatus("sem_interesse")}>Não tenho interesse</button>
        )}
        {t.status !== "arquivada" && t.status !== "nova" && (
          <button type="button" disabled={busy} onClick={() => setStatus("arquivada")}>Arquivar</button>
        )}
        {t.status !== "nova" && (
          <button type="button" disabled={busy} className="link" onClick={() => setStatus("nova")}>
            {t.status === "sem_interesse" ? "Reconsiderar" : "Voltar para nova"}
          </button>
        )}
      </div>
      <p className="muted small">O Job Radar não envia candidaturas: abra o anúncio, candidate-se no site e registre aqui.</p>

      {applying && (
        <div className="apply-form">
          <label>Data e hora da candidatura
            <input type="datetime-local" value={appliedAt} max={toLocalInput(null)}
              onChange={(e) => setAppliedAt(e.target.value)} />
          </label>
          <label>Plataforma
            <select value={source} onChange={(e) => setSource(e.target.value)}>
              {platforms.map(([sid, name]) => <option key={sid} value={sid}>{name}</option>)}
            </select>
          </label>
        </div>
      )}
      {(applying || t.status !== "nova") && (
        <div className="apply-form">
          <label>Link de acompanhamento (opcional)
            <input type="url" placeholder="https://…" value={followup} onChange={(e) => setFollowup(e.target.value)} />
          </label>
          <label>Observações
            <textarea rows={3} maxLength={MAX_NOTES} value={notes} onChange={(e) => setNotes(e.target.value)} />
            <span className="muted small">{notes.length}/{MAX_NOTES} · guardadas cifradas neste computador</span>
          </label>
          {t.original_url && <p className="muted small">Link original preservado: {t.original_url}</p>}
          <div className="actions">
            {applying ? (<>
              <button type="button" className="primary" disabled={busy} onClick={() => void saveApplied()}>
                Registrar candidatura
              </button>
              <button type="button" className="link" onClick={() => setApplying(false)}>Cancelar</button>
            </>) : (
              <button type="button" disabled={busy || !dirty} onClick={saveNotes}>Salvar observações</button>
            )}
          </div>
        </div>
      )}

      {d.status_history.length > 0 && (
        <details>
          <summary>Histórico de status ({d.status_history.length})</summary>
          <ul className="small plain">
            {d.status_history.map((h, i) => (
              <li key={i}>
                {formatDateTime(h.at)}: {TRACKING_STATUS[h.from_status]} → <strong>{TRACKING_STATUS[h.to_status]}</strong>
                {h.note && <span className="muted"> · {h.note}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

/** Exclusão individual, sempre com confirmação. */
function DeleteBox({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const [asking, setAsking] = useState(false);
  const [block, setBlock] = useState(true);
  const [error, setError] = useState<string | null>(null);
  if (!asking) {
    return <button type="button" className="link danger" onClick={() => setAsking(true)}>Excluir do histórico…</button>;
  }
  const confirm = async () => {
    try { await api.deleteOpportunity(id, block); onDeleted(); } catch (e) { setError((e as Error).message); }
  };
  return (
    <div className="confirm" role="alertdialog" aria-label="Confirmar exclusão">
      <p><strong>Excluir esta vaga do histórico?</strong> A ficha, o acompanhamento e as observações serão apagados.</p>
      <label className="check">
        <input type="checkbox" checked={block} onChange={(e) => setBlock(e.target.checked)} />
        Não mostrar de novo se ela for publicada outra vez
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions">
        <button type="button" className="danger" onClick={() => void confirm()}>Excluir</button>
        <button type="button" className="link" onClick={() => setAsking(false)}>Cancelar</button>
      </div>
    </div>
  );
}

function Scores({ d, busy, revalidate }: { d: OpportunityDetail; busy: boolean; revalidate: (() => void) | null }) {
  const f = d.fit_details;
  return (
    <div className="detail-grid">
      <div>
        <h4>Compatibilidade: {d.fit_score} ({FIT_BAND[f.band]})</h4>
        {f.blocks.length > 0 && <p className="error small">Fila secundária: {f.blocks.join(" ")}</p>}
        <table className="table compact">
          <tbody>
            {f.components.map((c) => (
              <tr key={c.key}>
                <td>{c.label}</td>
                <td className="num">{c.points.toLocaleString("pt-BR")} / {c.weight}</td>
                <td className="muted small">{c.notes.join(" ")}</td>
              </tr>
            ))}
            {f.keywords.points !== 0 && (
              <tr><td>Palavras-chave</td><td className="num">{f.keywords.points > 0 ? "+" : ""}{f.keywords.points}</td>
                <td className="muted small">
                  {f.keywords.plus.length > 0 && `Extras na vaga: ${f.keywords.plus.join(", ")}. `}
                  {f.keywords.minus.length > 0 && `Negativas na descrição: ${f.keywords.minus.join(", ")}.`}
                </td></tr>
            )}
            {f.penalty > 0 && <tr><td>Penalidade</td><td className="num">−{f.penalty}</td>
              <td className="muted small">Trabalho principal de infraestrutura, suporte ou DevOps.</td></tr>}
          </tbody>
        </table>
        <p className="small">
          <strong>Tecnologias pedidas que você tem:</strong> {f.required.met.join(", ") || "nenhuma"}<br />
          <strong>Que faltam no seu currículo:</strong> {f.required.missing.join(", ") || "nenhuma"}
          {f.differentials.met.length + f.differentials.missing.length > 0 && (<><br />
            <strong>Diferenciais:</strong> atende {f.differentials.met.join(", ") || "nenhum"}
            {f.differentials.missing.length > 0 && `; faltam ${f.differentials.missing.join(", ")}`}</>)}
        </p>
      </div>
      <div>
        <h4>Confiabilidade: {d.reliability_score}</h4>
        <table className="table compact">
          <tbody>
            {d.reliability_details.items.map((i) => (
              <tr key={i.label}><td>{i.label}</td><td className="num">{i.points > 0 ? "+" : ""}{i.points}</td></tr>
            ))}
          </tbody>
        </table>
        <h4>Atividade: {ACTIVITY[d.activity_state]}</h4>
        <ul className="small plain">{d.activity_evidence.map((e) => <li key={e}>{e}</li>)}</ul>
        {revalidate && (
          <button type="button" disabled={busy} onClick={revalidate}>{busy ? "Verificando…" : "Revalidar agora"}</button>
        )}
        <h4>Onde aparece</h4>
        <ul className="small plain">
          {d.sources.map((s) => (
            <li key={s.source_id + s.url}>
              {d.is_test ? s.name : <a href={s.url} target="_blank" rel="noreferrer">{s.name}</a>}
              <span className="muted"> · visto de {formatDateTime(s.first_seen_at)} a {formatDateTime(s.last_seen_at)}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Requirements({ d }: { d: OpportunityDetail }) {
  const s = d.sections;
  return (
    <>
      {s.requirements && (<details open><summary>Requisitos</summary><pre className="description">{s.requirements}</pre></details>)}
      {s.differentials && (<details><summary>Diferenciais</summary><pre className="description">{s.differentials}</pre></details>)}
      <details>
        <summary>Descrição completa</summary>
        <pre className="description">{d.description || "Sem descrição."}</pre>
      </details>
    </>
  );
}
