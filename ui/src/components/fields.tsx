import { useId, useState, type ReactNode } from "react";

interface FieldProps { label: string; help?: ReactNode; children: ReactNode; htmlFor?: string }

export function Field({ label, help, children, htmlFor }: FieldProps) {
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {help && <small className="help">{help}</small>}
    </div>
  );
}

export function TextField(props: {
  label: string; value: string; onChange: (v: string) => void; help?: ReactNode;
  placeholder?: string; multiline?: boolean; type?: string;
}) {
  const id = useId();
  const { label, value, onChange, help, placeholder, multiline, type } = props;
  return (
    <Field label={label} help={help} htmlFor={id}>
      {multiline ? (
        <textarea id={id} value={value} placeholder={placeholder} rows={4} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input id={id} type={type ?? "text"} value={value} placeholder={placeholder}
          onChange={(e) => onChange(e.target.value)} />
      )}
    </Field>
  );
}

export function NumberField(props: {
  label: string; value: number | null; onChange: (v: number | null) => void; help?: ReactNode;
  min?: number; max?: number; step?: number; allowEmpty?: boolean;
}) {
  const id = useId();
  const { label, value, onChange, help, min, max, step, allowEmpty } = props;
  return (
    <Field label={label} help={help} htmlFor={id}>
      <input id={id} type="number" inputMode="decimal" value={value ?? ""} min={min} max={max} step={step ?? 1}
        onChange={(e) => {
          const raw = e.target.value;
          if (raw === "") return onChange(allowEmpty ? null : (min ?? 0));
          const n = Number(raw);
          if (!Number.isNaN(n)) onChange(n);
        }} />
    </Field>
  );
}

export function Checkbox(props: { label: ReactNode; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="check">
      <input type="checkbox" checked={props.checked} onChange={(e) => props.onChange(e.target.checked)} />
      <span>{props.label}</span>
    </label>
  );
}

export function CheckboxGroup<K extends string>(props: {
  label: string; options: Record<K, string>; value: K[]; onChange: (v: K[]) => void; help?: ReactNode;
}) {
  const { label, options, value, onChange, help } = props;
  const keys = Object.keys(options) as K[];
  return (
    <fieldset className="field">
      <legend>{label}</legend>
      <div className="check-group">
        {keys.map((k) => (
          <Checkbox key={k} label={options[k]} checked={value.includes(k)}
            onChange={(on) => onChange(on ? keys.filter((x) => x === k || value.includes(x)) : value.filter((x) => x !== k))} />
        ))}
      </div>
      {help && <small className="help">{help}</small>}
    </fieldset>
  );
}

export function Select<K extends string>(props: {
  label: string; options: Record<K, string>; value: K; onChange: (v: K) => void; help?: ReactNode;
}) {
  const id = useId();
  const { label, options, value, onChange, help } = props;
  return (
    <Field label={label} help={help} htmlFor={id}>
      <select id={id} value={value} onChange={(e) => onChange(e.target.value as K)}>
        {(Object.keys(options) as K[]).map((k) => <option key={k} value={k}>{options[k]}</option>)}
      </select>
    </Field>
  );
}

/** Lista de palavras: Enter ou vírgula adiciona; colar várias linhas adiciona todas. */
export function TagInput(props: {
  label: string; value: string[]; onChange: (v: string[]) => void; help?: ReactNode; placeholder?: string;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const { label, value, onChange, help, placeholder } = props;

  const add = (raw: string) => {
    const parts = raw.split(/[\n,;]/).map((p) => p.trim()).filter(Boolean);
    const next = [...value];
    for (const p of parts) if (!next.some((v) => v.toLowerCase() === p.toLowerCase())) next.push(p);
    if (next.length !== value.length) onChange(next);
    setText("");
  };

  return (
    <Field label={label} help={help} htmlFor={id}>
      <div className="tags">
        {value.map((v) => (
          <span className="tag" key={v}>
            {v}
            <button type="button" aria-label={`Remover ${v}`} onClick={() => onChange(value.filter((x) => x !== v))}>×</button>
          </span>
        ))}
        <input id={id} value={text} placeholder={placeholder ?? "Digite e tecle Enter"}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(text); }
            else if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
          }}
          onBlur={() => text.trim() && add(text)}
          onPaste={(e) => {
            const pasted = e.clipboardData.getData("text");
            if (/[\n,;]/.test(pasted)) { e.preventDefault(); add(pasted); }
          }} />
      </div>
    </Field>
  );
}
