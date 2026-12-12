import type { ReactNode } from "react";

/** Editor genérico de listas de objetos (experiências, formação, locais...). */
export function ListEditor<T>(props: {
  label: string;
  items: T[];
  onChange: (items: T[]) => void;
  create: () => T;
  render: (item: T, update: (patch: Partial<T>) => void) => ReactNode;
  title?: (item: T, index: number) => string;
  addLabel?: string;
  emptyText?: string;
  compact?: boolean;
}) {
  const { label, items, onChange, create, render, title, addLabel, emptyText, compact } = props;
  const update = (i: number, patch: Partial<T>) => onChange(items.map((it, j) => (j === i ? { ...it, ...patch } : it)));
  const move = (i: number, d: -1 | 1) => {
    const j = i + d;
    if (j < 0 || j >= items.length) return;
    const next = [...items];
    [next[i], next[j]] = [next[j], next[i]];
    onChange(next);
  };

  return (
    <section className="list-editor">
      <div className="list-head">
        <h3>{label}</h3>
        <button type="button" onClick={() => onChange([...items, create()])}>{addLabel ?? "Adicionar"}</button>
      </div>
      {items.length === 0 && <p className="muted">{emptyText ?? "Nada cadastrado."}</p>}
      {items.map((item, i) => (
        <div className={compact ? "list-item compact" : "list-item"} key={i}>
          <div className="list-item-head">
            <strong>{title ? title(item, i) : `#${i + 1}`}</strong>
            <span className="actions">
              <button type="button" className="ghost" aria-label="Mover para cima" disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
              <button type="button" className="ghost" aria-label="Mover para baixo" disabled={i === items.length - 1}
                onClick={() => move(i, 1)}>↓</button>
              <button type="button" className="ghost danger" onClick={() => onChange(items.filter((_, j) => j !== i))}>
                Remover
              </button>
            </span>
          </div>
          <div className={compact ? "row" : "grid"}>{render(item, (patch) => update(i, patch))}</div>
        </div>
      ))}
    </section>
  );
}
