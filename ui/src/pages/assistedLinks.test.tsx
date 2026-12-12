// Outras plataformas → Links de busca: um link por cargo no local escolhido e marca de "aberta". Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { AssistedLinks } from "../api/types";
import { AssistedPage, openedLabel } from "./AssistedPage";

const places = ["Cidade TESTE", "Remoto"];
const terms = Array.from({ length: 10 }, (_, i) => `Cargo TESTE ${i + 1}`);
const data: AssistedLinks = {
  terms: terms.length, places,
  platforms: [{
    id: "linkedin", name: "LinkedIn", enabled: true, note: "", source_note: "", fixed_url: null, fixed_key: null,
    fixed_opened_at: null,
    rows: terms.map((t) => ({ term: t, links: places.map((p) => ({
      place: p, url: `https://exemplo.invalid/?q=${encodeURIComponent(t)}&l=${encodeURIComponent(p)}`,
      key: `linkedin|${t}|${p}`, opened_at: t === "Cargo TESTE 2" && p === "Remoto" ? "2026-12-10T12:00:00+00:00" : null,
    })) })),
  }],
};

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Links de busca", () => {
  it("mostra um link por cargo no local escolhido, 8 cargos primeiro, e marca o link aberto", async () => {
    vi.spyOn(api, "assistedLinks").mockResolvedValue(data);
    const mark = vi.spyOn(api, "assistedOpened").mockResolvedValue({ key: "", opened_at: "" });
    render(<AssistedPage />);
    await screen.findByText("Cargo TESTE 1");
    let links = screen.getAllByRole("link", { name: "Abrir busca" });
    expect(links).toHaveLength(8);
    expect(links[0].getAttribute("href")).toContain("Cidade%20TESTE");
    expect(screen.queryByText("Cargo TESTE 9")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Mostrar todos os 10 cargos" }));
    expect(screen.getAllByRole("link", { name: "Abrir busca" })).toHaveLength(10);

    fireEvent.click(screen.getByRole("radio", { name: "Remoto" }));
    links = screen.getAllByRole("link", { name: "Abrir busca" });
    expect(links[0].getAttribute("href")).toContain("Remoto");
    expect(screen.getByText(/✓ aberta em/)).toBeTruthy();  // aberta antes (veio do servidor)
    expect(screen.getByText(/1 de 10 buscas abertas/)).toBeTruthy();

    fireEvent.click(links[0]);
    await waitFor(() => expect(mark).toHaveBeenCalledWith("linkedin|Cargo TESTE 1|Remoto"));
    expect(screen.getByText(/✓ aberta hoje às/)).toBeTruthy();
    expect(screen.getByText(/2 de 10 buscas abertas/)).toBeTruthy();
  });

  it("openedLabel diz hoje ou a data", () => {
    const now = new Date("2026-12-12T15:00:00");
    expect(openedLabel(new Date("2026-12-12T14:10:00").toISOString(), now)).toMatch(/^hoje às 14:10$/);
    expect(openedLabel(new Date("2026-12-10T09:00:00").toISOString(), now)).toBe("em 10/12");
  });
});
