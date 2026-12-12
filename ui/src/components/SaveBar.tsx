/** Barra fixa de salvar: deixa claro se há algo pendente e quando foi salvo. */
export function SaveBar(props: {
  dirty: boolean; saving: boolean; savedAt: Date | null; error: string | null;
  onSave: () => void; onDiscard: () => void;
}) {
  const { dirty, saving, savedAt, error, onSave, onDiscard } = props;
  let status = "Sem alterações.";
  if (dirty) status = "Alterações não salvas.";
  else if (savedAt) status = `Salvo às ${savedAt.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}.`;
  return (
    <div className="savebar" role="region" aria-label="Salvar alterações">
      <div>
        <span className={dirty ? "status pending" : "status"}>{status}</span>
        {error && <pre className="error" role="alert">{error}</pre>}
      </div>
      <div className="actions">
        <button type="button" className="ghost" disabled={!dirty || saving} onClick={onDiscard}>Descartar</button>
        <button type="button" className="primary" disabled={!dirty || saving} onClick={onSave}>
          {saving ? "Salvando…" : "Salvar"}
        </button>
      </div>
    </div>
  );
}
