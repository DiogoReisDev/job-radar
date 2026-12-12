import { Fragment, useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { BulkAction, HistoryFilters, HistoryPage, TrackingOptions, TrackingStatus, TrackingSummary } from "../api/types";
import { OpportunitySheet } from "../components/OpportunitySheet";
import { ACTIVITY, MODALITY, TRACKING_STATUS, formatDateTime } from "../labels";

const PAGE = 50;
const COUNTERS: { key: TrackingStatus | "total"; label: string }[] = [
  { key: "enviar", label: "Para enviar" },
  { key: "enviada", label: "Enviadas" },
  { key: "arquivada", label: "Arquivadas" },
  { key: "sem_interesse", label: "Descartadas" },
  { key: "nova", label: "Novas" },
  { key: "total", label: "Total no histórico" },
];
const BULK_LABEL: Record<BulkAction, string> = { archive: "Arquivar", discard: "Não tenho interesse", delete: "Excluir" };

/** Histórico permanente de vagas e candidaturas: contadores, filtros, ficha e ações em massa. */
export function ApplicationsPage() {
  const [summary, setSummary] = useState<TrackingSummary | null>(null);
  const [options, setOptions] = useState<TrackingOptions | null>(null);
  const [filters, setFilters] = useState<HistoryFilters>({});
  const [applied, setApplied] = useState<HistoryFilters>({});
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<HistoryPage | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    Promise.all([api.trackingSummary(), api.trackingOptions(), api.history(applied, PAGE, offset)])
      .then(([s, o, p]) => {
        setSummary(s); setOptions(o); setPage(p); setError(null);
        setSelected((sel) => new Set([...sel].filter((id) => p.items.some((r) => r.id === id))));
      })
      .catch((e) => setError((e as Error).message));
  }, [applied, offset, version]);

  const apply = (f: HistoryFilters) => { setApplied(f); setOffset(0); setOpen(null); };
  const set = (k: keyof HistoryFilters, v: string) => setFilters((f) => ({ ...f, [k]: v }));
  const byStatus = (key: TrackingStatus | "total") => {
    const f = { ...filters, status: key === "total" ? "" as const : key };
    setFilters(f);
    apply(f);
  };

  return (
    <>
      <section className="card">
        <h1>Candidaturas</h1>
        <p className="muted">Tudo o que as buscas encontraram fica aqui, mesmo depois de limpar uma execução.
          O Job Radar não se candidata por você: abra o anúncio, candidate-se e registre na ficha.</p>
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="ok" role="status">{notice}</p>}
        {summary && (
          <div className="counters" role="group" aria-label="Contadores">
            {COUNTERS.map((c) => (
              <button key={c.key} type="button" onClick={() => byStatus(c.key)}
                className={(applied.status || "total") === c.key ? "counter active" : "counter"}>
                <strong>{summary.counters[c.key]}</strong><span>{c.label}</span>
              </button>
            ))}
          </div>
        )}
        {summary && summary.applied_by_source.length > 0 && (
          <p className="small">
            <strong>Candidaturas por plataforma:</strong>{" "}
            {summary.applied_by_source.map((s) => `${s.name} (${s.total})`).join(" · ")}
          </p>
        )}
        {summary && summary.orphan_blocks > 0 && (
          <p className="muted small">
            {summary.orphan_blocks} vaga(s) excluída(s) continuam bloqueadas caso sejam publicadas de novo.{" "}
            <button type="button" className="link" onClick={async () => {
              const r = await api.clearOrphanBlocks();
              setNotice(`${r.cleared} bloqueio(s) removido(s): essas vagas podem voltar a aparecer.`);
              reload();
            }}>Liberar</button>
          </p>
        )}
      </section>

      <section className="card">
        <form className="filters" onSubmit={(e) => { e.preventDefault(); apply(filters); }}>
          <label>Busca livre<input type="search" value={filters.q ?? ""} placeholder="palavras do título, empresa ou descrição"
            onChange={(e) => set("q", e.target.value)} /></label>
          <label>Empresa<input value={filters.company ?? ""} onChange={(e) => set("company", e.target.value)} /></label>
          <label>Cargo<input value={filters.title ?? ""} onChange={(e) => set("title", e.target.value)} /></label>
          <label>Status
            <select value={filters.status ?? ""} onChange={(e) => set("status", e.target.value)}>
              <option value="">Todos</option>
              {options?.statuses.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label>Plataforma
            <select value={filters.source ?? ""} onChange={(e) => set("source", e.target.value)}>
              <option value="">Todas</option>
              {options?.sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label>Categoria
            <select value={filters.category ?? ""} onChange={(e) => set("category", e.target.value)}>
              <option value="">Todas</option>
              {options?.categories.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label>De<input type="date" value={filters.date_from ?? ""} onChange={(e) => set("date_from", e.target.value)} /></label>
          <label>Até<input type="date" value={filters.date_to ?? ""} onChange={(e) => set("date_to", e.target.value)} /></label>
          <div className="actions">
            <button type="submit" className="primary">Filtrar</button>
            <button type="button" className="link" onClick={() => { setFilters({}); apply({}); }}>Limpar filtros</button>
          </div>
          <p className="muted small">Datas: dia da candidatura; para vagas sem candidatura, dia em que foi encontrada.</p>
        </form>

        <BulkBar ids={[...selected]} onDone={(msg) => { setNotice(msg); setSelected(new Set()); setOpen(null); reload(); }}
          onError={setError} />

        {!page ? <p className="muted">Carregando…</p> : page.items.length === 0 ? (
          <p className="muted">Nenhuma vaga com esses filtros.</p>
        ) : (
          <table className="table history">
            <thead>
              <tr>
                <th><input type="checkbox" aria-label="Selecionar todas desta página"
                  checked={page.items.every((r) => selected.has(r.id))}
                  onChange={(e) => setSelected(e.target.checked ? new Set(page.items.map((r) => r.id)) : new Set())} /></th>
                <th>Vaga</th><th>Status</th><th>Plataforma</th><th className="num">Compat.</th><th>Data</th><th />
              </tr>
            </thead>
            <tbody>
              {page.items.map((r) => (
                <Fragment key={r.id}>
                  <tr className={open === r.id ? "open" : undefined}>
                    <td><input type="checkbox" aria-label={`Selecionar ${r.title}`} checked={selected.has(r.id)}
                      onChange={(e) => setSelected((s) => {
                        const n = new Set(s);
                        if (e.target.checked) n.add(r.id); else n.delete(r.id);
                        return n;
                      })} /></td>
                    <td>
                      {r.is_test && <span className="badge test">TESTE</span>} <strong>{r.title}</strong>
                      <div className="muted small">
                        {[r.company || "Empresa não informada", r.modality === "remoto" ? "Remota"
                          : [r.modality ? MODALITY[r.modality] : null, r.city].filter(Boolean).join(" · "),
                        r.category_label, ACTIVITY[r.activity_state]].filter(Boolean).join(" · ")}
                      </div>
                    </td>
                    <td><span className={`badge st-${r.tracking_status}`}>{TRACKING_STATUS[r.tracking_status]}</span></td>
                    <td className="small">{r.applied_via_name ?? r.best_source_name}</td>
                    <td className="num">{r.fit_score ?? "—"}</td>
                    <td className="small">
                      {r.applied_at ? <>enviada {formatDateTime(r.applied_at)}</> : <>encontrada {formatDateTime(r.first_found_at)}</>}
                    </td>
                    <td><button type="button" className="link" aria-expanded={open === r.id}
                      onClick={() => setOpen(open === r.id ? null : r.id)}>{open === r.id ? "Fechar" : "Ficha"}</button></td>
                  </tr>
                  {open === r.id && (
                    <tr className="sheet-row"><td colSpan={7}>
                      <OpportunitySheet id={r.id} onChanged={reload} onDeleted={() => setOpen(null)} />
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        )}
        {page && page.total > PAGE && (
          <div className="pager">
            <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Anteriores</button>
            <span className="muted small">{offset + 1}–{Math.min(offset + PAGE, page.total)} de {page.total}</span>
            <button type="button" disabled={offset + PAGE >= page.total} onClick={() => setOffset(offset + PAGE)}>Próximas</button>
          </div>
        )}
      </section>
    </>
  );
}

/** Ações em massa. Excluir sempre pede confirmação e oferece "não mostrar de novo". */
export function BulkBar({ ids, onDone, onError }: {
  ids: number[]; onDone: (msg: string) => void; onError: (msg: string) => void;
}) {
  const [confirming, setConfirming] = useState<BulkAction | null>(null);
  const [block, setBlock] = useState(true);
  const [busy, setBusy] = useState(false);
  if (ids.length === 0) return null;

  const go = async (action: BulkAction) => {
    setBusy(true);
    try {
      const r = await api.bulk(ids, action, block);
      onDone(action === "delete" ? `${r.deleted} vaga(s) excluída(s).`
        : action === "archive" ? `${r.updated} vaga(s) arquivada(s).` : `${r.updated} vaga(s) marcada(s) como sem interesse.`);
      setConfirming(null);
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="bulk" role="region" aria-label="Ações em massa">
      <strong>{ids.length} selecionada(s)</strong>
      {(["archive", "discard", "delete"] as BulkAction[]).map((a) => (
        <button key={a} type="button" disabled={busy} className={a === "delete" ? "danger" : undefined}
          onClick={() => setConfirming(a)}>{BULK_LABEL[a]}</button>
      ))}
      {confirming && (
        <div className="confirm" role="alertdialog" aria-label="Confirmar ação em massa">
          <p>
            <strong>{BULK_LABEL[confirming]} {ids.length} vaga(s)?</strong>{" "}
            {confirming === "delete" && "Fichas, acompanhamentos e observações serão apagados do histórico."}
            {confirming === "discard" && "Elas não voltam nas próximas buscas, mesmo se forem republicadas."}
            {confirming === "archive" && "Elas saem das listas da busca, mas continuam aqui."}
          </p>
          {confirming === "delete" && (
            <label className="check">
              <input type="checkbox" checked={block} onChange={(e) => setBlock(e.target.checked)} />
              Não mostrar de novo se forem publicadas outra vez
            </label>
          )}
          <div className="actions">
            <button type="button" className={confirming === "delete" ? "danger" : "primary"} disabled={busy}
              onClick={() => void go(confirming)}>Confirmar</button>
            <button type="button" className="link" onClick={() => setConfirming(null)}>Cancelar</button>
          </div>
        </div>
      )}
    </div>
  );
}
