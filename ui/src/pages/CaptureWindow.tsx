import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { CaptureState } from "../api/types";
import { ResumePick } from "../components/ResumePick";
import { FIT_BAND } from "../labels";

const SOURCE_NAME: Record<string, string> = {
  linkedin: "LinkedIn", gupy: "Gupy", indeed: "Indeed", vagas_com: "Vagas.com", catho: "Catho", infojobs: "InfoJobs",
  geekhunter: "GeekHunter", remotar: "Remotar", trampos: "Trampos", coodesh: "Coodesh", greenhouse: "Greenhouse",
  lever: "Lever", ashby: "Ashby", programathor: "Programathor", nube: "Nube", ciee: "CIEE", himalayas: "Himalayas",
  cia_estagios: "Cia de Estágios", github_vagas: "GitHub", manual: "site da empresa",
};

/**
 * Telinha do modo captura (janela pequena, sempre por cima). O usuário copia a vaga que está vendo e aqui aparece
 * a nota. Nada é salvo até ele clicar em Salvar.
 */
export function CaptureWindow() {
  const [st, setSt] = useState<CaptureState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [form, setForm] = useState({ title: "", company: "", location: "" });
  const [busy, setBusy] = useState(false);
  const [paste, setPaste] = useState("");
  const shownVersion = useRef(-1);
  const draftKey = useRef("");

  const apply = (s: CaptureState) => {
    shownVersion.current = s.version;
    setSt(s);
    const key = s.draft ? `${s.draft.title}|${s.draft.company}|${s.draft.location}|${s.draft.chars}` : "";
    if (key !== draftKey.current) {  // vaga nova copiada: recarrega os campos
      draftKey.current = key;
      setForm(s.draft ? { title: s.draft.title, company: s.draft.company, location: s.draft.location }
        : { title: "", company: "", location: "" });
      if (s.draft) setNotice(null);
    }
  };

  useEffect(() => {
    document.title = "Job Radar — captura";
    api.captureStart().then(apply).catch((e) => setError((e as Error).message));
    const t = window.setInterval(() => {
      api.captureState().then((s) => { if (s.version !== shownVersion.current) apply(s); }).catch(() => {});
    }, 600);
    return () => window.clearInterval(t);
  }, []);

  const act = async (fn: () => Promise<CaptureState>, ok?: (s: CaptureState) => string | null) => {
    setBusy(true);
    setError(null);
    try {
      const s = await fn();
      apply(s);
      if (ok) setNotice(ok(s));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!st) return <main className="capture"><p className="muted">{error ?? "Ligando o modo captura…"}</p></main>;
  const p = st.preview;
  const d = st.draft;
  const edited = !!d && (form.title !== d.title || form.company !== d.company || form.location !== d.location);
  const source = p?.source ? SOURCE_NAME[p.source] ?? p.source : null;

  return (
    <main className="capture">
      <header className="capture-head">
        <strong>Modo captura</strong>
        <span className={st.active ? "badge run-running" : "badge"}>{st.active ? "● ligado" : "desligado"}</span>
        <span className="muted small">
          {st.counts.analisadas} analisada{st.counts.analisadas === 1 ? "" : "s"} · {st.counts.salvas} salva
          {st.counts.salvas === 1 ? "" : "s"}
        </span>
      </header>
      {!st.active && (
        <button type="button" className="primary" onClick={() => void act(api.captureStart)}>Ligar de novo</button>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="ok" role="status">{notice}</p>}

      {!d && (
        <section className="capture-help">
          <ol>
            <li>Abra uma vaga no navegador (LinkedIn, Gupy, Indeed…).</li>
            <li>Clique no texto da vaga e aperte <kbd>Ctrl</kbd>+<kbd>A</kbd> e depois <kbd>Ctrl</kbd>+<kbd>C</kbd>.</li>
            <li>A nota aparece aqui. Para salvar com o link: clique na barra de endereço e <kbd>Ctrl</kbd>+<kbd>L</kbd>,{" "}
              <kbd>Ctrl</kbd>+<kbd>C</kbd> (antes ou depois, tanto faz).</li>
          </ol>
          <p className="muted small">
            Só leio o que você copia enquanto esta janela está aberta, e só aproveito o que parece anúncio de vaga.
            Nada é salvo sem você clicar em Salvar. Fechar esta janela desliga a captura.
          </p>
          {!st.clipboard && (
            <p className="notice small">A leitura automática só funciona no Windows: cole a vaga abaixo.</p>
          )}
          <details>
            <summary>Ou cole o texto da vaga aqui</summary>
            <textarea aria-label="Texto da vaga" rows={5} value={paste} onChange={(e) => setPaste(e.target.value)} />
            <button type="button" disabled={busy || paste.trim().length < 20}
              onClick={() => void act(() => api.captureText(paste), () => { setPaste(""); return null; })}>
              Analisar</button>
          </details>
        </section>
      )}

      {d && p && (
        <section className="capture-card">
          <div className={`capture-score band-${p.band}${p.blocked ? " blocked" : ""}`} aria-label={`Nota ${p.score}`}>
            <span className="num">{p.score}</span>
            <span className="lbl">{p.blocked ? "Fora do perfil" : FIT_BAND[p.band as keyof typeof FIT_BAND] ?? p.band}</span>
          </div>
          {p.blocked && <ul className="capture-blocks">{p.blocks.map((b) => <li key={b}>{b}</li>)}</ul>}
          {p.known && (
            <p className="notice small">
              Já está no app ({p.known.status}). Salvar de novo só junta as informações.
            </p>
          )}
          {p.rejected && <p className="notice small">{p.rejected}</p>}
          {p.ignored && <p className="notice small">{p.ignored} Ignore de novo ou salve, se mudou de ideia.</p>}
          {!p.blocked && <ResumePick pick={p.resume} />}
          <p className="small muted">{p.category}</p>
          <ul className="capture-reasons small">
            {p.reasons.map((r) => <li key={r}>{r}</li>)}
          </ul>
          {(p.required.met.length > 0 || p.required.missing.length > 0) && (
            <p className="small">
              {p.required.met.length > 0 && <span className="ok">✓ {p.required.met.join(", ")}</span>}
              {p.required.met.length > 0 && p.required.missing.length > 0 && " · "}
              {p.required.missing.length > 0 && <span className="warn-text">✗ {p.required.missing.join(", ")}</span>}
            </p>
          )}

          <div className="capture-fields">
            <label>Cargo<input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></label>
            <label>Empresa<input value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} /></label>
            <label>Local<input value={form.location} placeholder="Ex.: Barueri, SP · Híbrido"
              onChange={(e) => setForm({ ...form, location: e.target.value })} /></label>
            {edited && (
              <button type="button" disabled={busy} onClick={() => void act(() => api.captureEdit(form))}>
                Recalcular a nota</button>
            )}
          </div>

          <p className={st.link ? "small ok" : "small muted"}>
            {st.link ? `✓ Link copiado${source ? ` (${source})` : ""}`
              : "○ Sem link: na barra de endereço, Ctrl+L e Ctrl+C"}
          </p>
          <div className="row">
            <button type="button" className="primary" disabled={busy || !form.title.trim()}
              onClick={() => void act(() => api.captureSave({ ...form, url: st.link }),
                (s) => (s.saved ? `Salva em Candidaturas → Novas. ${s.saved.official.found ? s.saved.official.message : ""}` : null))}>
              Salvar</button>
            <button type="button" disabled={busy} onClick={() => void act(api.captureIgnore,
              () => "Ignorada (aviso se ela aparecer de novo). Copie a próxima vaga.")}
              title="Descarta esta vaga e lembra dela: se você copiar a mesma vaga de novo, a janelinha avisa.">Ignorar</button>
          </div>
        </section>
      )}
    </main>
  );
}
