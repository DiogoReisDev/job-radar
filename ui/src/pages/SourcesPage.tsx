import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Source } from "../api/types";
import { SOURCE_MODE } from "../labels";

const TIER = { 1: "Prioridade 1 — principais", 2: "Prioridade 2 — complementares", 3: "Prioridade 3 — páginas de empresas (ATS)", 4: "Prioridade 4 — comunidades" } as Record<number, string>;

export function SourcesPage() {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => { api.listSources().then(setSources).catch((e) => setError(e.message)); }, []);

  const toggle = async (s: Source) => {
    setError(null);
    try {
      await api.setSourceEnabled(s.id, !s.enabled);
      setSources((cur) => cur?.map((x) => (x.id === s.id ? { ...x, enabled: !s.enabled } : x)) ?? null);
      setSaved(`${s.name}: ${s.enabled ? "desativada" : "ativada"}. Salvo.`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="page">
      <h1>Fontes</h1>
      <p className="muted">
        <strong>Automático</strong>: o app consulta sozinho, respeitando as regras do site.{" "}
        <strong>Assistido</strong>: o site não permite automação; o app monta os links de busca para você abrir e
        importa as vagas que você colar. Nenhuma integração está pronta ainda — elas chegam na Etapa 6.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {saved && <p className="ok" role="status">{saved}</p>}
      {[1, 2, 3, 4].map((tier) => (
        <section className="card" key={tier}>
          <h2>{TIER[tier]}</h2>
          <div className="table-wrap"><table className="table">
            <thead>
              <tr><th>Ativa</th><th>Fonte</th><th>Modo</th><th>Situação</th><th>Observação</th></tr>
            </thead>
            <tbody>
              {sources?.filter((s) => s.tier === tier).map((s) => (
                <tr key={s.id}>
                  <td><input type="checkbox" aria-label={`Ativar ${s.name}`} checked={s.enabled} onChange={() => void toggle(s)} /></td>
                  <td>{s.name}</td>
                  <td><span className={`badge mode-${s.mode}`}>{SOURCE_MODE[s.mode]}</span></td>
                  <td>{s.implemented
                    ? (s.mode === "assisted" ? "Links e importação (tela Outras plataformas)" : "Integrada")
                    : <span className="muted">Ainda não integrada</span>}</td>
                  <td className="muted">{s.last_error ?? s.note}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </section>
      ))}
    </div>
  );
}
