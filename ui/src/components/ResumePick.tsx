import { useState } from "react";
import { api } from "../api/client";
import type { ResumePick as Pick } from "../api/types";

/** Copiar caminho (para colar na janela "Abrir" do site) e mostrar o arquivo na pasta do app. */
export function ResumeFileActions({ resumeId, path }: { resumeId: number; path: string }) {
  const [msg, setMsg] = useState<string | null>(null);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(path);
      setMsg("Caminho copiado: cole no campo \"Nome\" da janela de anexar do site.");
    } catch {
      setMsg(`Copie à mão: ${path}`);
    }
  };
  const show = async () => {
    try {
      const { shown } = await api.showResumeFile(resumeId);
      setMsg(shown ? null : `O arquivo está em ${path}`);
    } catch (e) {
      setMsg((e as Error).message);
    }
  };
  return (
    <>
      <span className="actions">
        <button type="button" onClick={() => void show()}>Mostrar na pasta</button>
        <button type="button" onClick={() => void copy()}>Copiar caminho</button>
      </span>
      {msg && <small className="help" role="status">{msg}</small>}
    </>
  );
}

/** Qual currículo enviar para esta vaga, e por quê. Sem arquivo anexado, explica como ligar a indicação. */
export function ResumePick({ pick }: { pick: Pick | null | undefined }) {
  if (!pick) {
    return (
      <p className="muted small">
        Para eu indicar qual currículo enviar, anexe o PDF ou Word de cada um na tela Currículos.
      </p>
    );
  }
  return (
    <section className="resume-pick" aria-label="Currículo indicado">
      <div className="small muted">Currículo para enviar</div>
      <strong className="resume-file">{pick.file_name}</strong>
      <ul className="small">{pick.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
      <ResumeFileActions resumeId={pick.resume_id} path={pick.file_path} />
    </section>
  );
}
