import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Education, Experience, Language, Project, ResumeImportOut, ResumeIn, ResumeOut, Technology } from "../api/types";
import { emptyResumeData } from "../api/types";
import { CheckboxGroup, Select, TagInput, TextField } from "../components/fields";
import { ListEditor } from "../components/ListEditor";
import { ResumeFileActions } from "../components/ResumePick";
import { SaveBar } from "../components/SaveBar";
import { useEditable } from "../components/useEditable";
import { DEGREE, DOC_LANGUAGE, EDU_STATUS, LANG_LEVEL, RESUME_FOCUS, TECH_LEVEL } from "../labels";
import { confirmLeave } from "../unsaved";

export function ResumesPage() {
  const [list, setList] = useState<ResumeOut[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = async (select?: number | null) => {
    try {
      const items = await api.listResumes();
      setList(items);
      setSelected((cur) => {
        const want = select !== undefined ? select : cur;
        return items.some((r) => r.id === want) ? want : (items[0]?.id ?? null);
      });
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => { void refresh(); }, []);

  const fileInput = useRef<HTMLInputElement>(null);
  const [imported, setImported] = useState<ResumeImportOut | null>(null);
  const [importing, setImporting] = useState(false);

  const importFile = async (file: File) => {
    if (!confirmLeave()) return;
    setError(null);
    if (file.size > 5 * 1024 * 1024) { setError("Arquivo maior que 5 MB."); return; }
    setImporting(true);
    try {
      const out = await api.importResume(file.name, await toBase64(file));
      setImported(out);
      await refresh(out.resume.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setImporting(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const create = async (base?: ResumeOut) => {
    if (!confirmLeave()) return;
    const name = base ? `${base.name} (cópia)` : `Currículo ${(list?.length ?? 0) + 1}`;
    const r = await api.createResume({ name, data: base ? base.data : emptyResumeData() });
    await refresh(r.id);
  };

  return (
    <div className="page">
      <h1>Currículos</h1>
      <p className="muted">
        Cadastre só o que você realmente tem. O Job Radar nunca presume conhecimento que não está aqui. A versão
        principal é a usada na nota das vagas. Tem mais de um currículo? Anexe o arquivo de cada um: em cada vaga o app
        indica qual enviar.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="split">
        <aside className="card list-pane">
          {list?.length === 0 && <p className="muted">Nenhum currículo ainda.</p>}
          <ul className="plain">
            {list?.map((r) => (
              <li key={r.id}>
                <button type="button" className={r.id === selected ? "nav-item active" : "nav-item"}
                  onClick={() => confirmLeave() && setSelected(r.id)}>
                  {r.name} {r.is_primary && <span className="badge">principal</span>}{" "}
                  {r.file && !r.file.missing && <span title="Com arquivo para enviar">📄</span>}
                </button>
              </li>
            ))}
          </ul>
          <div className="stack">
            <button type="button" disabled={importing} onClick={() => fileInput.current?.click()}>
              {importing ? "Lendo arquivo…" : "Importar de arquivo"}
            </button>
            <input ref={fileInput} type="file" hidden accept=".pdf,.docx,.odt,.txt,.md"
              aria-label="Arquivo do currículo"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) void importFile(f); }} />
            <small className="help">PDF, Word (.docx), OpenDocument (.odt) ou texto. Lido aqui no computador,
              sem enviar para nenhum serviço. Vira uma versão nova para você conferir, e o PDF ou Word já fica
              guardado para envio.</small>
            <button type="button" className="ghost" onClick={() => void create()}>Novo currículo em branco</button>
            {selected !== null && list && (
              <button type="button" className="ghost" onClick={() => void create(list.find((r) => r.id === selected))}>
                Duplicar selecionado
              </button>
            )}
          </div>
        </aside>
        {selected !== null && list?.find((r) => r.id === selected) && (
          <div className="editor-col">
            {imported && imported.resume.id === selected && (
              <ImportNotice info={imported} onClose={() => setImported(null)} />
            )}
            <ResumeEditor key={selected} resume={list.find((r) => r.id === selected)!} onChanged={refresh} />
          </div>
        )}
      </div>
    </div>
  );
}

const FOUND_LABEL: Record<string, string> = {
  tecnologias: "tecnologias", experiencias: "experiências", formacoes: "formações", projetos: "projetos",
  idiomas: "idiomas", certificacoes: "cursos/certificações",
};

export function ImportNotice({ info, onClose }: { info: ResumeImportOut; onClose: () => void }) {
  const found = Object.entries(info.found).map(([k, n]) => `${n} ${FOUND_LABEL[k] ?? k}`).join(" · ");
  return (
    <section className="card notice" role="status">
      <div className="list-head">
        <h2>Currículo importado — confira antes de usar</h2>
        <button type="button" className="ghost" onClick={onClose}>Fechar aviso</button>
      </div>
      <p className="small">Encontrado no arquivo: {found}.</p>
      <ul className="small">
        {info.warnings.map((w) => <li key={w}>{w}</li>)}
        <li>O app só preencheu o que está escrito no arquivo. Corrija ou complete o que quiser e clique em Salvar.
          {!info.resume.is_primary && " Para a busca usar esta versão, clique em \"Tornar principal\"."}</li>
      </ul>
    </section>
  );
}

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? "");
    reader.onerror = () => reject(new Error("Não consegui ler o arquivo."));
    reader.readAsDataURL(file);
  });
}

/** Arquivo que o usuário envia nas candidaturas: anexar, renomear, achar na pasta. Salva na hora. */
export function FileCard({ resume, onChanged }: { resume: ResumeOut; onChanged: () => Promise<void> | void }) {
  const input = useRef<HTMLInputElement>(null);
  const file = resume.file;
  const stem = file ? file.name.replace(/\.[^.]+$/, "") : "";
  const ext = file ? file.name.slice(stem.length) : "";
  const [name, setName] = useState(stem);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => setName(stem), [stem]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try { await fn(); await onChanged(); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const attach = (f: File) => act(async () => {
    if (f.size > 5 * 1024 * 1024) throw new Error("Arquivo maior que 5 MB.");
    await api.attachResumeFile(resume.id, f.name, await toBase64(f));
  });

  return (
    <section className="card file-card" aria-label="Arquivo para enviar">
      <h2>Arquivo para enviar</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {!file && <p className="muted small">Nenhum arquivo ainda. Anexe o PDF ou Word deste currículo para o app indicar
        em quais vagas enviar.</p>}
      {file?.missing && <p className="error">O arquivo {file.name} não está mais na pasta do app. Anexe de novo.</p>}
      {file && !file.missing && (
        <>
          <div className="file-name">
            <TextField label="Nome do arquivo (é o que o recrutador vê)" value={name} onChange={setName} />
            <span className="muted">{ext}</span>
            <button type="button" disabled={busy || !name.trim() || name.trim() === stem}
              onClick={() => void act(() => api.renameResumeFile(resume.id, name))}>Renomear</button>
          </div>
          <ResumeFileActions resumeId={resume.id} path={file.path} />
          <small className="help">Este arquivo fica na pasta do app sem cifra, para você conseguir anexar nos sites.</small>
        </>
      )}
      <div className="actions">
        <button type="button" className={file && !file.missing ? "ghost" : "primary"} disabled={busy}
          onClick={() => input.current?.click()}>{file ? "Trocar arquivo" : "Anexar PDF ou Word"}</button>
        {file && <button type="button" className="ghost danger" disabled={busy}
          onClick={() => window.confirm(`Tirar o arquivo ${file.name} da pasta do app?`)
            && void act(() => api.removeResumeFile(resume.id))}>Remover arquivo</button>}
      </div>
      <input ref={input} type="file" hidden accept=".pdf,.docx,.doc,.odt" aria-label="Arquivo para enviar deste currículo"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void attach(f); }} />
    </section>
  );
}

function ResumeEditor({ resume, onChanged }: { resume: ResumeOut; onChanged: (select?: number | null) => Promise<void> }) {
  const ed = useEditable<ResumeIn>(
    async () => ({ name: resume.name, data: resume.data }),
    async (d) => {
      const saved = await api.updateResume(resume.id, d);
      void onChanged(resume.id);
      return { name: saved.name, data: saved.data };
    },
  );
  const r = ed.draft;
  if (!r) return null;
  const set = (patch: Partial<ResumeIn["data"]>) => ed.setDraft({ ...r, data: { ...r.data, ...patch } });

  const remove = async () => {
    if (!window.confirm(`Excluir o currículo "${resume.name}"${resume.file ? " e o arquivo dele" : ""}? Isso não pode ser desfeito.`)) return;
    await api.deleteResume(resume.id);
    await onChanged(null);
  };

  return (
    <div className="editor">
      <FileCard resume={resume} onChanged={() => onChanged(resume.id)} />
      <section className="card">
        <div className="list-head">
          <h2>{resume.is_primary ? "Versão principal" : "Versão alternativa"}</h2>
          <span className="actions">
            {!resume.is_primary && (
              <button type="button" onClick={async () => { await api.setPrimaryResume(resume.id); await onChanged(resume.id); }}>
                Tornar principal
              </button>
            )}
            <button type="button" className="ghost danger" onClick={() => void remove()}>Excluir</button>
          </span>
        </div>
        <TextField label="Nome desta versão" value={r.name} onChange={(name) => ed.setDraft({ ...r, name })}
          placeholder="Ex.: Backend, QA, RPA" />
        <CheckboxGroup label="Foco deste currículo" options={RESUME_FOCUS} value={r.data.focus}
          onChange={(focus) => set({ focus })}
          help={r.data.focus.length > 0
            ? "Usado para indicar em quais vagas enviar este currículo. Marque só o que ele destaca."
            : `Nada marcado: o app deduz pelo texto (${resume.inferred_focus.map((f) => RESUME_FOCUS[f]).join(", ")
              || "nenhuma área clara"}). Marcar deixa a indicação mais certeira.`} />
        <Select label="Idioma do arquivo" options={DOC_LANGUAGE} value={r.data.doc_language}
          onChange={(doc_language) => set({ doc_language })}
          help="Anúncio em inglês recebe a indicação do currículo em inglês, se houver." />
        <TextField label="Resumo profissional" multiline value={r.data.summary} onChange={(summary) => set({ summary })} />
      </section>

      <section className="card">
        <ListEditor<Technology> label="Tecnologias" items={r.data.technologies} compact
          onChange={(technologies) => set({ technologies })} create={() => ({ name: "", level: "basico" })}
          title={(t) => t.name || "Nova tecnologia"} addLabel="Adicionar tecnologia"
          emptyText="Informe cada tecnologia com o nível real de domínio."
          render={(t, up) => (
            <>
              <TextField label="Tecnologia" value={t.name} onChange={(name) => up({ name })} />
              <Select label="Nível" options={TECH_LEVEL} value={t.level} onChange={(level) => up({ level })} />
            </>
          )} />
        <TagInput label="Competências" value={r.data.skills} onChange={(skills) => set({ skills })}
          help="Ex.: testes automatizados, modelagem de dados, Git." />
      </section>

      <section className="card">
        <ListEditor<Experience> label="Experiência profissional" items={r.data.experiences}
          onChange={(experiences) => set({ experiences })}
          create={() => ({ company: "", role: "", start: "", end: "", description: "", technologies: [] })}
          title={(e) => [e.role, e.company].filter(Boolean).join(" — ") || "Nova experiência"}
          addLabel="Adicionar experiência"
          render={(e, up) => (
            <>
              <TextField label="Empresa" value={e.company} onChange={(company) => up({ company })} />
              <TextField label="Cargo" value={e.role} onChange={(role) => up({ role })} />
              <TextField label="Início" type="month" value={e.start} onChange={(start) => up({ start })} />
              <TextField label="Fim" type="month" value={e.end} onChange={(end) => up({ end })} help="Vazio = emprego atual." />
              <div className="span-2">
                <TextField label="O que você fazia" multiline value={e.description} onChange={(description) => up({ description })} />
              </div>
              <div className="span-2">
                <TagInput label="Tecnologias usadas" value={e.technologies} onChange={(technologies) => up({ technologies })} />
              </div>
            </>
          )} />
      </section>

      <section className="card">
        <ListEditor<Education> label="Formação" items={r.data.education} onChange={(education) => set({ education })}
          create={() => ({ institution: "", course: "", degree: "graduacao", status: "cursando", start: "", end_expected: "" })}
          title={(e) => [e.course, e.institution].filter(Boolean).join(" — ") || "Nova formação"}
          addLabel="Adicionar formação"
          render={(e, up) => (
            <>
              <TextField label="Instituição" value={e.institution} onChange={(institution) => up({ institution })} />
              <TextField label="Curso" value={e.course} onChange={(course) => up({ course })} />
              <Select label="Grau" options={DEGREE} value={e.degree} onChange={(degree) => up({ degree })}
                help="Bacharelado, Tecnólogo e Licenciatura são tipos de graduação. Se não souber, use Graduação." />
              <Select label="Situação" options={EDU_STATUS} value={e.status} onChange={(status) => up({ status })} />
              <TextField label="Início" type="month" value={e.start} onChange={(start) => up({ start })} />
              <TextField label="Conclusão (prevista)" type="month" value={e.end_expected}
                onChange={(end_expected) => up({ end_expected })} />
            </>
          )} />
      </section>

      <section className="card">
        <ListEditor<Project> label="Projetos" items={r.data.projects} onChange={(projects) => set({ projects })}
          create={() => ({ name: "", description: "", technologies: [], url: "" })}
          title={(p) => p.name || "Novo projeto"} addLabel="Adicionar projeto"
          render={(p, up) => (
            <>
              <TextField label="Nome" value={p.name} onChange={(name) => up({ name })} />
              <TextField label="Link" value={p.url} onChange={(url) => up({ url })} />
              <div className="span-2">
                <TextField label="Descrição" multiline value={p.description} onChange={(description) => up({ description })} />
              </div>
              <div className="span-2">
                <TagInput label="Tecnologias" value={p.technologies} onChange={(technologies) => up({ technologies })} />
              </div>
            </>
          )} />
      </section>

      <section className="card">
        <ListEditor<Language> label="Idiomas" items={r.data.languages} compact
          onChange={(languages) => set({ languages })} create={() => ({ name: "", level: "basico" })}
          title={(l) => l.name || "Novo idioma"} addLabel="Adicionar idioma"
          render={(l, up) => (
            <>
              <TextField label="Idioma" value={l.name} onChange={(name) => up({ name })} />
              <Select label="Nível" options={LANG_LEVEL} value={l.level} onChange={(level) => up({ level })} />
            </>
          )} />
        <TagInput label="Certificações e cursos" value={r.data.certifications}
          onChange={(certifications) => set({ certifications })} />
      </section>

      <SaveBar dirty={ed.dirty} saving={ed.saving} savedAt={ed.savedAt} error={ed.error}
        onSave={ed.submit} onDiscard={ed.discard} />
    </div>
  );
}
