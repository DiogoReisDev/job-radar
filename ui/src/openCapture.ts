import { api } from "./api/client";

/** Abre a telinha do modo captura (no app: janela própria; no navegador de desenvolvimento: uma aba pequena). */
export async function openCapture() {
  try {
    await api.captureWindow();
  } catch {
    window.open("/?view=capture", "jobradar-captura", "width=400,height=640");
  }
}
