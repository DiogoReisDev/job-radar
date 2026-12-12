// Marca global de "há alterações não salvas", para avisar antes de trocar de tela.
let dirty = false;

export const setDirty = (v: boolean) => { dirty = v; };
export const isDirty = () => dirty;

export function confirmLeave(): boolean {
  return !dirty || window.confirm("Há alterações não salvas nesta tela. Sair sem salvar?");
}
