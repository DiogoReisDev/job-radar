import { useCallback, useEffect, useRef, useState } from "react";
import { setDirty } from "../unsaved";

/** Carrega um objeto, mantém um rascunho editável e salva só quando o usuário pede. */
export function useEditable<T>(load: () => Promise<T>, save: (draft: T) => Promise<T>) {
  const [original, setOriginal] = useState<T | null>(null);
  const [draft, setDraft] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const loadRef = useRef(load);
  loadRef.current = load;

  const reload = useCallback(async () => {
    setError(null);
    try {
      const v = await loadRef.current();
      setOriginal(v);
      setDraft(v);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => { void reload(); }, [reload]);

  const dirty = original !== null && JSON.stringify(original) !== JSON.stringify(draft);
  useEffect(() => {
    setDirty(dirty);
    return () => setDirty(false);
  }, [dirty]);

  const submit = async () => {
    if (!draft) return;
    setSaving(true);
    setError(null);
    try {
      const v = await save(draft);
      setOriginal(v);
      setDraft(v);
      setSavedAt(new Date());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const discard = () => setDraft(original);

  return { draft, setDraft, dirty, error, saving, savedAt, submit, discard, reload };
}
