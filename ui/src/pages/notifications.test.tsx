// Tela de Avisos (sininho). Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { NotificationItem } from "../api/types";
import { NotificationsPage } from "./NotificationsPage";

const item = (over: Partial<NotificationItem> = {}): NotificationItem => ({
  id: 1, created_at: "2026-12-12T10:00:00+00:00", kind: "empresa_seguida", company: "Empresa TESTE",
  title: "Empresa TESTE: 2 vagas compatíveis com o seu perfil (Backend)",
  body: "Estágio Backend TESTE (nota 82). Abra a Busca para conferir e enviar seu currículo.",
  opportunity_ids: [10, 11], read_at: null, ...over,
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("NotificationsPage", () => {
  it("lista o aviso e 'Ver na Busca' marca como lido e vai para a Busca", async () => {
    vi.spyOn(api, "notifications").mockResolvedValue({ unread: 1, items: [item()] });
    const mark = vi.spyOn(api, "markNotificationsRead").mockResolvedValue({ unread: 0 });
    const goSearch = vi.fn();
    const changed = vi.fn();
    render(<NotificationsPage goSearch={goSearch} onChanged={changed} />);
    expect(await screen.findByText(/2 vagas compatíveis/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Ver na Busca" }));
    expect(goSearch).toHaveBeenCalled();
    expect(mark).toHaveBeenCalledWith([1]);
    await waitFor(() => expect(changed).toHaveBeenCalled());
  });

  it("sem avisos explica como receber", async () => {
    vi.spyOn(api, "notifications").mockResolvedValue({ unread: 0, items: [] });
    render(<NotificationsPage goSearch={() => {}} onChanged={() => {}} />);
    expect(await screen.findByText(/Siga empresas na tela Empresas/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Marcar todos como lidos" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
