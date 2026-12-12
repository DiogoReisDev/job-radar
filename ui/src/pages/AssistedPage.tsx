import { useEffect, useState } from "react";
import { api } from "../api/client";
import { openCapture } from "../openCapture";
import type { AssistedLink, AssistedLinks, AssistedRow, ImportIn, ImportResult } from "../api/types";
import { OpportunitySheet } from "../components/OpportunitySheet";

const blank: ImportIn = { url: "", title: "", company: "", location: "", description: "" };

/** Quantos cargos aparecem antes do "Mostrar todos" (os primeiros são os do Perfil, na ordem dele). */
export const TOP_TERMS = 8;

/** "hoje às 14:10" / "em 10/12" */
export function openedLabel(iso: string, now: Date = new Date()): string {
  const d = new Date(iso);
  const hm = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return `hoje às ${hm}`;
  return `em ${d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })}`;
}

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
  const [chosenPlace, setPlace] = useState<string>("");
  const [showAll, setShowAll] = useState(false);
  const [opened, setOpened] = useState<Record<string, string>>({});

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

  // Um link por cargo: o usuário escolhe o local uma vez (a busca por cidade do LinkedIn/Indeed já pega as vizinhas).
  const placeOptions = data?.places ?? [];
  const place = placeOptions.includes(chosenPlace) ? chosenPlace : (placeOptions[0] ?? "");
  const linksFor = (r: AssistedRow): AssistedLink[] => {
    const one = r.links.filter((l) => l.place === place);
    return one.length ? one : r.links;  // plataformas sem esse local (ex.: Remotar só remoto) mostram o que têm
  };
  const openedOf = (key: string, fromServer: string | null) => opened[key] ?? fromServer;
  const visibleRows = current ? (showAll ? current.rows : current.rows.slice(0, TOP_TERMS)) : [];
  const openedCount = current?.rows.filter((r) => linksFor(r).some((l) => openedOf(l.key, l.opened_at))).length ?? 0;
  const markOpened = (key: string) => {
    setOpened((o) => ({ ...o, [key]: new Date().toISOString() }));
    api.assistedOpened(key).catch(() => undefined);  // só uma marca visual; falhar não atrapalha a busca
  };

  return (
    <div className="page">
      <h1>Outras plataformas</h1>
      <p className="muted">
        {listNames(data?.platforms.map((p) => p.name) ?? []) || "Estas plataformas"} ficam em{" "}
        <strong>modo assistido</strong>:
        o app não acessa essas plataformas (os Termos ou o robots.txt delas não permitem coleta automática). Abra os
        links de busca no seu navegador e traga as vagas boas pelo <strong>modo captura</strong> ou por
        <strong>Importar vaga</strong>.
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
        <p className="muted small">
          Cada link abre <strong>a busca da plataforma</strong> (uma lista com várias vagas), não uma vaga só. Abra,
          clique nas vagas da lista uma por uma e, com o <strong>modo captura</strong> aberto, copie cada uma (Ctrl+A,
          Ctrl+C) para ver a nota. Cargos parecidos trazem vagas repetidas: a janelinha avisa quando a vaga já está no
          app ou quando você já a ignorou. O app não consulta nada; só monta os endereços.
        </p>
        <div className="row tabs" role="tablist">
          {enabled.map((p) => (
            <button key={p.id} type="button" role="tab" aria-selected={p.id === platform}
              className={p.id === platform ? "tab active" : "tab"} onClick={() => setPlatform(p.id)}>{p.name}</button>
          ))}
        </div>
        {current && (
          <>
            {current.note && <p className="muted small">{current.note}</p>}
            {current.fixed_url && current.fixed_key && (
              <p>
                <a href={current.fixed_url} target="_blank" rel="noreferrer"
                  onClick={() => markOpened(current.fixed_key!)}>Abrir a lista de vagas de {current.name}</a>
                {openedOf(current.fixed_key, current.fixed_opened_at) && (
                  <span className="opened small"> ✓ aberta {openedLabel(openedOf(current.fixed_key, current.fixed_opened_at)!)}</span>
                )}
              </p>
            )}
            {current.rows.length > 0 && (
              <>
                {placeOptions.length > 1 && (
                  <div className="row place-picker" role="radiogroup" aria-label="Local da busca">
                    <span className="small muted">Local:</span>
                    {placeOptions.map((pl) => (
                      <button key={pl} type="button" role="radio" aria-checked={pl === place}
                        className={pl === place ? "chip active" : "chip"} onClick={() => setPlace(pl)}>{pl}</button>
                    ))}
                  </div>
                )}
                <p className="small muted">
                  {openedCount} de {current.rows.length} buscas abertas nos últimos 7 dias
                  {placeOptions.length > 1 ? ` (${place})` : ""}.
                </p>
                <div className="table-wrap"><table className="table">
                  <thead><tr><th>Cargo</th><th>Busca</th></tr></thead>
                  <tbody>
                    {visibleRows.map((r) => (
                      <tr key={r.term}>
                        <td>{r.term}</td>
                        <td className="links">{linksFor(r).map((l) => {
                          const when = openedOf(l.key, l.opened_at);
                          return (
                            <span key={l.key} className="link-cell">
                              <a href={l.url} target="_blank" rel="noreferrer" onClick={() => markOpened(l.key)}>
                                {linksFor(r).length > 1 ? `Abrir (${l.place})` : "Abrir busca"}</a>
                              {when && <span className="opened small"> ✓ aberta {openedLabel(when)}</span>}
                            </span>
                          );
                        })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table></div>
                {current.rows.length > TOP_TERMS && (
                  <button type="button" className="link-button" onClick={() => setShowAll((v) => !v)}>
                    {showAll ? `Mostrar só os ${TOP_TERMS} primeiros cargos` : `Mostrar todos os ${current.rows.length} cargos`}
                  </button>
                )}
              </>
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
