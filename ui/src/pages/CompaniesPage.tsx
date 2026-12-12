import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Ats, BoardFound, BoardSuggestion, Company, CompanyIn, DiscoverResult } from "../api/types";
import { ATS, ATS_API, boardUrl, formatDateTime } from "../labels";

const blank: CompanyIn = { company: "", ats: "desconhecido", board: "", enabled: true };
const isApi = (ats: string) => (ATS_API as readonly string[]).includes(ats);
const describe = (f: BoardFound) => `${ATS[f.ats]} “${f.board}” (${f.jobs} vaga${f.jobs === 1 ? "" : "s"} agora)`;

/** Mensagem do resultado de "Descobrir" para uma empresa. */
export function discoverMessage(r: DiscoverResult): string {
  const name = r.company.company;
  if (r.applied) return `${name}: quadro encontrado e verificado — ${describe(r.applied)}.`;
  if (r.candidate) return `${name}: achei ${describe(r.candidate)}, mas o nome é só parte do da empresa. Confira o link e use se for ela.`;
  const empty = r.found.find((f) => f.jobs === 0);
  const extra = empty ? ` (${ATS[empty.ats]} “${empty.board}” existe, mas está sem vagas).` : ".";
  const problems = r.problems.length ? ` Problemas: ${r.problems.join(" ")}` : "";
  return `${name}: nenhum quadro Greenhouse, Lever ou Ashby com vagas para ${r.tried.map((t) => `“${t}”`).join(", ")}${extra}`
    + " Ela pode usar Gupy, Workday ou site próprio: continue seguindo para receber avisos quando aparecer em outra"
    + " fonte, e use Outras plataformas para procurar lá." + problems;
}

export function CompaniesPage() {
  const [items, setItems] = useState<Company[] | null>(null);
  const [suggestions, setSuggestions] = useState<BoardSuggestion[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string[]>([]);
  const [form, setForm] = useState<CompanyIn>(blank);
  const [busy, setBusy] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Record<number, BoardFound>>({});

  const load = () => Promise.all([api.listCompanies(), api.boardSuggestions()])
    .then(([c, s]) => { setItems(c); setSuggestions(s); })
    .catch((e) => setError(e.message));
  useEffect(() => { void load(); }, []);

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setError(null);
    setStatus([]);
    try {
      await fn();
      await load();
      setStatus([ok]);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const discover = async (ids: number[]) => {
    setError(null);
    setStatus([]);
    const msgs: string[] = [];
    for (const [i, id] of ids.entries()) {
      const name = items?.find((c) => c.id === id)?.company ?? "";
      setBusy(ids.length > 1 ? `Procurando ${i + 1} de ${ids.length}: ${name}…` : `Procurando o quadro de ${name}…`);
      try {
        const r = await api.discoverBoard(id);
        msgs.push(discoverMessage(r));
        if (r.candidate) setCandidates((c) => ({ ...c, [id]: r.candidate! }));
      } catch (e) {
        msgs.push(`${name}: ${(e as Error).message}`);
      }
      setStatus([...msgs]);
    }
    setBusy(null);
    await load();
  };

  const verify = async (c: Company) => {
    setBusy(`Verificando ${c.company}…`);
    await run(async () => {
      const r = await api.verifyBoard(c.id);
      setCandidates((x) => { const n = { ...x }; delete n[c.id]; return n; });
      return r;
    }, `${c.company}: quadro verificado agora.`);
    setBusy(null);
  };

  const useCandidate = async (c: Company, f: BoardFound) => {
    setBusy(`Verificando ${c.company}…`);
    await run(async () => {
      await api.updateCompany(c.id, { company: c.company, ats: f.ats, board: f.board, enabled: c.enabled });
      await api.verifyBoard(c.id);
      setCandidates((x) => { const n = { ...x }; delete n[c.id]; return n; });
    }, `${c.company}: usando ${describe(f)}.`);
    setBusy(null);
  };

  const addSuggestion = async (s: BoardSuggestion) => {
    setBusy(`Adicionando ${s.company}…`);
    await run(async () => {
      const c = await api.createCompany({ company: s.company, ats: s.ats, board: s.board, enabled: true });
      await api.verifyBoard(c.id);
    }, `${s.company} adicionada e verificada.`);
    setBusy(null);
  };

  const unknown = (items ?? []).filter((c) => c.enabled && c.ats === "desconhecido");

  return (
    <div className="page">
      <h1>Empresas</h1>
      <p className="muted">
        Empresas em que você quer trabalhar. Para cada uma marcada como <strong>Seguir</strong>, o app:
      </p>
      <ul className="muted small">
        <li><strong>Busca as vagas direto no site de carreiras oficial</strong> quando a empresa usa Greenhouse,
          Lever ou Ashby (sistemas de vagas com lista pública). Para isso precisa do <em>quadro</em> dela — o
          endereço da lista de vagas. Clique em <strong>Descobrir</strong> e o app procura sozinho; se souber o
          link (ex.: <code>jobs.lever.co/empresa</code>), pode colar.</li>
        <li><strong>Avisa no sininho 🔔</strong> quando uma busca encontra vaga compatível com o seu perfil nessa
          empresa — vinda do quadro dela ou de qualquer outra fonte (LinkedIn não, porque é só assistido).</li>
      </ul>
      <p className="muted small">
        Empresa sem quadro encontrado (usa Gupy, Workday ou site próprio) também pode ser seguida: o aviso vem
        quando ela aparecer em outra fonte. Para essas, use também <strong>Outras plataformas</strong>.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {busy && <p className="muted" role="status">{busy}</p>}
      {status.length > 0 && <ul className="ok plain" role="status">{status.map((s) => <li key={s}>{s}</li>)}</ul>}

      <section className="card">
        <h2>Adicionar empresa</h2>
        <p className="muted small">Só o nome já basta: depois clique em Descobrir na lista para achar o quadro.</p>
        <form className="row" onSubmit={(e) => {
          e.preventDefault();
          void run(() => api.createCompany(form), `${form.company} adicionada.`).then(() => setForm(blank));
        }}>
          <CompanyFields value={form} onChange={setForm} />
          <button type="submit" className="primary" disabled={!form.company.trim()}>Adicionar</button>
        </form>
      </section>

      {suggestions.length > 0 && (
        <section className="card">
          <h2>Sugestões com quadro público</h2>
          <p className="muted small">Empresas brasileiras de tecnologia cujo quadro foi conferido por consulta real em
            07/12/2026 (vagas de todas as áreas e países naquele dia; a busca só traz as do Brasil ou remotas).</p>
          <ul className="plain suggestions">
            {suggestions.map((s) => (
              <li key={`${s.ats}-${s.board}`}>
                <strong>{s.company}</strong> <span className="muted small">· {ATS[s.ats]} “{s.board}” · {s.jobs} vagas</span>{" "}
                <button type="button" disabled={!!busy} onClick={() => void addSuggestion(s)}>Adicionar</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card">
        <div className="row spread">
          <h2>Lista ({items?.length ?? 0})</h2>
          {unknown.length > 0 && (
            <button type="button" disabled={!!busy} onClick={() => void discover(unknown.map((c) => c.id))}>
              Descobrir quadros das {unknown.length} não identificadas
            </button>
          )}
        </div>
        <div className="table-wrap"><table className="table">
          <thead><tr>
            <th>Empresa</th>
            <th title="Sistema de vagas que a empresa usa">Sistema de vagas</th>
            <th title="Identificador ou endereço da lista de vagas da empresa">Quadro</th>
            <th title="Buscar vagas desta empresa e avisar no sininho">Seguir</th>
            <th title="Última vez que o app conferiu que o quadro existe">Conferido em</th>
            <th />
          </tr></thead>
          <tbody>
            {items?.map((c) => (
              <CompanyRow key={`${c.id}-${c.company}-${c.ats}-${c.board}-${c.enabled}-${c.verified_at}`} company={c}
                busy={!!busy} candidate={candidates[c.id]}
                onSave={(v) => run(() => api.updateCompany(c.id, v), `${v.company} salva.`)}
                onDiscover={() => void discover([c.id])} onVerify={() => void verify(c)}
                onUseCandidate={(f) => void useCandidate(c, f)}
                onDelete={() => {
                  if (window.confirm(`Remover ${c.company} da lista?`)) void run(() => api.deleteCompany(c.id), `${c.company} removida.`);
                }} />
            ))}
          </tbody>
        </table></div>
      </section>
    </div>
  );
}

function CompanyFields({ value, onChange }: { value: CompanyIn; onChange: (v: CompanyIn) => void }) {
  return (
    <>
      <input aria-label="Empresa" placeholder="Empresa" value={value.company}
        onChange={(e) => onChange({ ...value, company: e.target.value })} />
      <select aria-label="ATS" value={value.ats} onChange={(e) => onChange({ ...value, ats: e.target.value as Ats })}>
        {(Object.keys(ATS) as Ats[]).map((k) => <option key={k} value={k}>{ATS[k]}</option>)}
      </select>
      <input aria-label="Identificador do quadro ou URL" placeholder="Identificador ou URL" value={value.board}
        onChange={(e) => onChange({ ...value, board: e.target.value })} />
    </>
  );
}

function CompanyRow({ company, busy, candidate, onSave, onDelete, onDiscover, onVerify, onUseCandidate }: {
  company: Company; busy: boolean; candidate?: BoardFound; onSave: (v: CompanyIn) => void; onDelete: () => void;
  onDiscover: () => void; onVerify: () => void; onUseCandidate: (f: BoardFound) => void;
}) {
  const [v, setV] = useState<CompanyIn>({ company: company.company, ats: company.ats, board: company.board, enabled: company.enabled });
  const dirty = v.company !== company.company || v.ats !== company.ats || v.board !== company.board || v.enabled !== company.enabled;
  const link = boardUrl(company.ats, company.board);
  const candLink = candidate ? boardUrl(candidate.ats, candidate.board) : null;
  return (
    <tr>
      <td><input aria-label="Empresa" value={v.company} onChange={(e) => setV({ ...v, company: e.target.value })} /></td>
      <td>
        <select aria-label="ATS" value={v.ats} onChange={(e) => setV({ ...v, ats: e.target.value as Ats })}>
          {(Object.keys(ATS) as Ats[]).map((k) => <option key={k} value={k}>{ATS[k]}</option>)}
        </select>
      </td>
      <td>
        <input aria-label="Quadro" value={v.board} onChange={(e) => setV({ ...v, board: e.target.value })} />
        {link && !dirty && <a className="small" href={link} target="_blank" rel="noreferrer">abrir quadro</a>}
        {candidate && (
          <div className="small">
            Possível: {ATS[candidate.ats]} “{candidate.board}” ({candidate.jobs} vagas){" "}
            {candLink && <a href={candLink} target="_blank" rel="noreferrer">conferir</a>}{" "}
            <button type="button" className="link" disabled={busy} onClick={() => onUseCandidate(candidate)}>usar</button>
          </div>
        )}
      </td>
      <td><input type="checkbox" aria-label="Seguir" checked={v.enabled} onChange={(e) => setV({ ...v, enabled: e.target.checked })} /></td>
      <td className="muted">{company.verified_at ? formatDateTime(company.verified_at) : "Não"}</td>
      <td className="actions">
        <button type="button" className="primary" disabled={!dirty || !v.company.trim()} onClick={() => onSave(v)}>Salvar</button>
        {isApi(company.ats) && company.board.trim()
          ? <button type="button" disabled={busy || dirty} onClick={onVerify}
              title="Confere se o quadro continua no ar e quantas vagas tem agora">Verificar</button>
          : <button type="button" disabled={busy || dirty} onClick={onDiscover}
              title="Procura o quadro de vagas oficial da empresa no Greenhouse, Lever e Ashby">Descobrir</button>}
        <button type="button" className="ghost danger" onClick={onDelete}
          title="Tira da lista (as vagas já encontradas continuam no histórico)">Remover</button>
      </td>
    </tr>
  );
}
