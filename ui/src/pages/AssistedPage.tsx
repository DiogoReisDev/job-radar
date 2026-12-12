import { useEffect, useState } from "react";
import { api } from "../api/client";
import { openCapture } from "../openCapture";
import type { AssistedLinks, ImportIn, ImportResult } from "../api/types";
import { OpportunitySheet } from "../components/OpportunitySheet";

const blank: ImportIn = { url: "", title: "", company: "", location: "", description: "" };

/** "A, B e C" */
export function listNames(names: string[]): string {
  return names.length < 2 ? (names[0] ?? "") : `${names.slice(0, -1).join(", ")} e ${names[names.length - 1]}`;
}

/** Título enviado: o digitado ou, se vazio, a primeira linha do texto colado. */
export function titleFor(form: ImportIn): string {
  if (form.title.trim()) return form.title.trim();
  return form.description.split("\n").map((l) => l.trim()).find((l) => l.length > 1)?.slice(0, 300) ?? "";
}

/** Mensagem do resultado da importação. */
export function importMessage(r: ImportResult): string {
  if (r.official.found) return `Importada (${r.source_name}). ${r.official.message} Ela foi conferida na fonte oficial.`;
  const where = r.assisted
    ? `Importada (${r.source_name}). O app não abre esse link: confira no navegador se a vaga ainda está aberta.`
    : `Importada (${r.source_name}).`;
  return `${where} ${r.official.message}`;
}

export function AssistedPage() {
  const [data, setData] = useState<AssistedLinks | null>(null);
  const [platform, setPlatform] = useState<string>("");
  const [form, setForm] = useState<ImportIn>(blank);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.assistedLinks().then((d) => {
      setData(d);
      setPlatform((p) => p || (d.platforms.find((x) => x.enabled && x.rows.length) ?? d.platforms.find((x) => x.enabled))?.id || "");
    }).catch((e) => setError((e as Error).message));
  }, []);

  const submit = async () => {
    const title = titleFor(form);
    if (!title) { setError("Informe o cargo ou cole o texto do anúncio."); return; }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.importJob({ ...form, title }));
      setForm(blank);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const enabled = data?.platforms.filter((p) => p.enabled) ?? [];
  const disabled = data?.platforms.filter((p) => !p.enabled) ?? [];
  const current = enabled.find((p) => p.id === platform);

  return (
    <div className="page">
      <h1>Outras plataformas</h1>
      <p className="muted">
        {listNames(data?.platforms.map((p) => p.name) ?? []) || "Estas plataformas"} ficam em{" "}
        <strong>modo assistido</strong>:
        o app não acessa essas plataformas (os Termos ou o robots.txt delas não permitem coleta automática). Abra os
        links de busca no seu navegador e, quando achar uma vaga boa, cole aqui em <strong>Importar vaga</strong>.
      </p>
      {error && <p className="error" role="alert">{error}</p>}

      <section className="card">
        <h2>Modo captura</h2>
        <p className="muted small">
          Para olhar muitas vagas rápido: abra a janelinha, navegue pelas vagas no seu navegador e, em cada uma, aperte
          Ctrl+A e Ctrl+C. A nota aparece na hora; você escolhe <strong>Salvar</strong> ou <strong>Ignorar</strong>.
          Quem copia é você: o app não acessa a plataforma, e nada é salvo sem o seu clique.
        </p>
        <button type="button" className="primary" onClick={() => void openCapture()}>Abrir modo captura</button>
      </section>

      <section className="card">
        <h2>Importar vaga</h2>
        <p className="muted small">Cole o link do anúncio e o texto dele. Se a empresa estiver na tela Empresas com
          quadro Greenhouse, Lever ou Ashby, o app procura a versão oficial da vaga e confere por lá.</p>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); void submit(); }}>
          <label>Link do anúncio
            <input aria-label="Link do anúncio" type="url" required placeholder="https://…" value={form.url}
              onChange={(e) => setForm({ ...form, url: e.target.value })} />
          </label>
          <div className="row">
            <label>Cargo
              <input aria-label="Cargo" placeholder="Se vazio, uso a 1ª linha do texto" value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </label>
            <label>Empresa
              <input aria-label="Empresa" value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
            </label>
            <label>Local
              <input aria-label="Local" placeholder="Ex.: Barueri, SP ou Remoto" value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })} />
            </label>
          </div>
          <label>Texto do anúncio
            <textarea aria-label="Texto do anúncio" rows={8} value={form.description}
              placeholder="Cole aqui a descrição, as responsabilidades e os requisitos."
              onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </label>
          <div><button type="submit" className="primary" disabled={busy || !form.url.trim()}>
            {busy ? "Importando…" : "Importar"}</button></div>
        </form>
        {result && (
          <div className="import-result">
            <p className="ok" role="status">{importMessage(result)}</p>
            <OpportunitySheet id={result.opportunity_id} />
          </div>
        )}
      </section>

      <section className="card">
        <h2>Links de busca</h2>
        {data && (
          <p className="muted small">{data.terms} termos do seu perfil × {data.places.join(", ")}. Os links só abrem a
            busca da própria plataforma; nada é consultado pelo app.</p>
        )}
        <div className="row tabs" role="tablist">
          {enabled.map((p) => (
            <button key={p.id} type="button" role="tab" aria-selected={p.id === platform}
              className={p.id === platform ? "tab active" : "tab"} onClick={() => setPlatform(p.id)}>{p.name}</button>
          ))}
        </div>
        {current && (
          <>
            {current.note && <p className="muted small">{current.note}</p>}
            {current.fixed_url && (
              <p><a href={current.fixed_url} target="_blank" rel="noreferrer">Abrir a lista de vagas de {current.name}</a></p>
            )}
            {current.rows.length > 0 && (
              <div className="table-wrap"><table className="table">
                <thead><tr><th>Termo</th><th>Abrir busca</th></tr></thead>
                <tbody>
                  {current.rows.map((r) => (
                    <tr key={r.term}>
                      <td>{r.term}</td>
                      <td className="links">{r.links.map((l) => (
                        <a key={l.place} href={l.url} target="_blank" rel="noreferrer">{l.place}</a>
                      ))}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            )}
          </>
        )}
        {data && enabled.length === 0 && <p className="muted">Nenhuma plataforma assistida está ativa na tela Fontes.</p>}
        {disabled.length > 0 && (
          <p className="muted small">Desativadas na tela Fontes: {disabled.map((p) => p.name).join(", ")}.</p>
        )}
      </section>
    </div>
  );
}
