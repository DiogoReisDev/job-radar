import { useEffect, useState } from "react";
import { api, subscribeSearch } from "../api/client";
import type { RunStatus, SearchSnapshot, SourceProgress, SourceRunStatus } from "../api/types";
import { formatDateTime } from "../labels";
import { SetupChecklist, setupSteps, type SetupStep } from "../onboarding";
import { Opportunities } from "./Opportunities";

const RUN_LABEL: Record<RunStatus, string> = {
  running: "Em andamento", paused: "Pausada", stopped: "Interrompida", done: "Concluída",
};
const SOURCE_LABEL: Record<SourceRunStatus, string> = {
  aguardando: "Aguardando", coletando: "Coletando", concluida: "Concluída", pausada: "Pausada",
  interrompida: "Interrompida", erro: "Erro", bloqueada: "Bloqueada",
};

export function SearchPage({ go }: { go: (page: "profile" | "resumes") => void }) {
  const [snap, setSnap] = useState<SearchSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState(true);
  const [steps, setSteps] = useState<SetupStep[] | null>(null);

  useEffect(() => {
    api.searchState().then(setSnap).catch((e) => setError(e.message));
    Promise.all([api.getProfile(), api.listResumes()])
      .then(([p, r]) => setSteps(setupSteps(p.profile, r.some((x) => x.is_primary))))
      .catch(() => setSteps(null));
    return subscribeSearch(setSnap, setLive);
  }, []);

  const act = async (fn: () => Promise<SearchSnapshot>, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return;
    setBusy(true);
    setError(null);
    try {
      setSnap(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const run = snap?.run ?? null;
  const status = run?.status;
  const canStart = !!snap && (!run || status === "done" || status === "stopped") && snap.available_sources > 0;

  return (
    <div className="page">
      <h1>Busca</h1>
      {steps && <SetupChecklist steps={steps} go={go} title="Antes da primeira busca" />}
      {snap?.demo && (
        <p className="notice" role="note">
          <strong>Modo demonstração:</strong> as fontes marcadas [TESTE] são fictícias e servem só para testar o motor.
          Nenhuma vaga delas é real.
        </p>
      )}

      <section className="card">
        <div className="toolbar">
          <button type="button" className="primary" disabled={busy || !canStart} onClick={() => act(api.searchStart)}>
            Iniciar busca
          </button>
          <button type="button" disabled={busy || status !== "running"} onClick={() => act(api.searchPause)}>Pausar</button>
          <button type="button" disabled={busy || status !== "paused"} onClick={() => act(api.searchResume)}>Continuar</button>
          <button type="button" disabled={busy || (status !== "running" && status !== "paused")}
            onClick={() => act(api.searchStop, "Interromper a busca? As vagas encontradas até agora continuam salvas.")}>
            Interromper
          </button>
          <button type="button" className="ghost danger" disabled={busy || !run || status === "running" || status === "paused"}
            onClick={() => run && act(() => api.searchClear(run.id),
              "Limpar os resultados desta execução? O histórico permanente de vagas e candidaturas não é apagado.")}>
            Limpar execução
          </button>
          {!live && <span className="muted">Reconectando ao progresso…</span>}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {snap && snap.available_sources === 0 && !run && (
          <p className="muted">Nenhuma fonte automática está integrada ainda — elas chegam na Etapa 6.</p>
        )}
        {run && snap?.totals && <Overview snap={snap} />}
      </section>

      {run && snap && snap.sources.length > 0 && (
        <section className="card">
          <h2>Por fonte</h2>
          <SourceTable sources={snap.sources} />
          <p className="muted small">
            Coletadas = anúncios lidos; únicas = depois de juntar repetidas; aprovadas = podem entrar na lista principal
            (até o limite por plataforma).
          </p>
        </section>
      )}

      {run && snap && (
        <Opportunities runId={run.id}
          version={`${run.status}|${snap.totals?.unique ?? 0}|${snap.totals?.validated ?? 0}|${snap.totals?.sources_finished ?? 0}`} />
      )}

    </div>
  );
}

function Overview({ snap }: { snap: SearchSnapshot }) {
  const run = snap.run!;
  const t = snap.totals!;
  return (
    <div className="overview">
      <div className="overview-head">
        <span className={`badge run-${run.status}`}>{RUN_LABEL[run.status]}</span>
        <span className="muted">
          Iniciada {formatDateTime(run.started_at)}
          {run.finished_at && ` · terminou ${formatDateTime(run.finished_at)}`}
        </span>
      </div>
      <div className="progress-line">
        <progress value={t.sources_finished} max={Math.max(1, t.sources_total)} aria-label="Fontes concluídas" />
        <span>{t.sources_finished} de {t.sources_total} fontes terminadas</span>
      </div>
      <dl className="stats">
        <div><dt>Coletadas</dt><dd>{t.collected}</dd></div>
        <div><dt>Únicas</dt><dd>{t.unique}</dd></div>
        <div><dt>Validadas</dt><dd>{t.validated}</dd></div>
        <div><dt>Descartadas</dt><dd>{t.discarded}</dd></div>
        <div><dt>Erros</dt><dd className={t.errors ? "warn" : ""}>{t.errors}</dd></div>
      </dl>
    </div>
  );
}

function SourceTable({ sources }: { sources: SourceProgress[] }) {
  return (
    <div className="table-wrap"><table className="table">
      <thead>
        <tr><th>Fonte</th><th>Estado</th><th>Progresso</th><th>Coletadas</th><th>Únicas</th><th>Validadas</th><th>Aprovadas</th><th>Erros</th></tr>
      </thead>
      <tbody>
        {sources.map((s) => (
          <tr key={s.id}>
            <td>
              {s.name}
              {s.last_error && <div className={s.status === "erro" || s.status === "bloqueada" ? "error small" : "muted small"}>{s.last_error}</div>}
            </td>
            <td><span className={`badge src-${s.status}`}>{SOURCE_LABEL[s.status]}</span></td>
            <td className="progress-cell"><SourceProgressCell s={s} /></td>
            <td>{s.collected}</td>
            <td>{s.unique}</td>
            <td>{s.validated}</td>
            <td>{s.approved}</td>
            <td>{s.errors}</td>
          </tr>
        ))}
      </tbody>
    </table></div>
  );
}

/** Porcentagem só quando a fonte informou o total; senão mostra o que foi feito, sem inventar número. */
function SourceProgressCell({ s }: { s: SourceProgress }) {
  if (s.percent !== null) {
    return (
      <span className="progress-line">
        <progress value={s.percent} max={100} aria-label={`Progresso de ${s.name}`} /> {s.percent}%
      </span>
    );
  }
  const pages = `${s.tasks_done} ${s.tasks_done === 1 ? "consulta processada" : "consultas processadas"}`;
  if (s.status === "bloqueada" || s.status === "erro") return <span className="muted">Encerrada · {pages}</span>;
  return <span className="muted">{s.status === "coletando" ? `${pages} · total desconhecido` : pages}</span>;
}
