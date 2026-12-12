// Candidaturas: query do histórico, ações em massa com confirmação e ficha. Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, historyQuery } from "../api/client";
import type { OpportunityDetail } from "../api/types";
import { OpportunitySheet } from "../components/OpportunitySheet";
import { toLocalInput } from "../labels";
import { BulkBar } from "./ApplicationsPage";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("historyQuery", () => {
  it("manda só os filtros preenchidos", () => {
    const q = historyQuery({ status: "", company: "  Empresa Teste ", q: "", date_from: "2026-12-01" }, 50, 0);
    expect(q).toBe("company=Empresa+Teste&date_from=2026-12-01&limit=50&offset=0");
  });
});

describe("toLocalInput", () => {
  it("formata para datetime-local no horário local", () => {
    const d = new Date(2026, 11, 7, 9, 5);
    expect(toLocalInput(d.toISOString())).toBe("2026-12-07T09:05");
  });
});

describe("BulkBar", () => {
  it("excluir pede confirmação e envia 'não mostrar de novo'", async () => {
    const bulk = vi.spyOn(api, "bulk").mockResolvedValue({ deleted: 2 });
    const done = vi.fn();
    render(<BulkBar ids={[1, 2]} onDone={done} onError={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Excluir" }));
    expect(bulk).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog").textContent).toContain("Excluir 2 vaga(s)?");
    fireEvent.click(screen.getByLabelText(/Não mostrar de novo/));
    fireEvent.click(screen.getByRole("button", { name: "Confirmar" }));
    await waitFor(() => expect(done).toHaveBeenCalledWith("2 vaga(s) excluída(s)."));
    expect(bulk).toHaveBeenCalledWith([1, 2], "delete", false);
  });

  it("some quando nada está selecionado", () => {
    const { container } = render(<BulkBar ids={[]} onDone={() => {}} onError={() => {}} />);
    expect(container.textContent).toBe("");
  });
});

function detail(over: Partial<OpportunityDetail> = {}): OpportunityDetail {
  return {
    id: 7, title: "[TESTE] Desenvolvedor Python Júnior", company: "Empresa Teste", description: "Descrição TESTE",
    best_url: "https://vagas.exemplo.invalid/7", official_apply_url: null, location_raw: "São Paulo - SP",
    city: "São Paulo", modality: "hibrido", seniority: "junior", contract: "clt", years_required: null,
    salary_min: 3000, salary_max: 4000, posted_at: null, first_found_at: "2026-12-07T12:00:00+00:00", is_test: true,
    activity_state: "ativa_confirmada", activity_evidence: [], last_validated_at: null, fit_score: 80,
    fit_details: {
      score: 80, band: "boa", blocked: false, blocks: [], category: { main: "backend", label: "Backend", infra_share: 0 },
      components: [], required: { met: [], missing: [] }, differentials: { met: [], missing: [] },
      keywords: { plus: [], minus: [], points: 0 }, penalty: 0, attention: [],
    },
    reliability_score: 60, reliability_details: { score: 60, items: [] },
    sources: [{ source_id: "t_a", name: "Fonte A (TESTE)", url: "https://vagas.exemplo.invalid/7",
      first_seen_at: "2026-12-07T12:00:00+00:00", last_seen_at: "2026-12-07T12:00:00+00:00" }],
    best_source_id: "t_a", state: "SP", category: "backend",
    sections: { responsibilities: "", requirements: "Python e SQL", differentials: "" },
    tracking: { status: "nova", applied_at: null, applied_via_source: null, applied_via_name: null, original_url: null,
      followup_url: "", notes: "", updated_at: null },
    status_history: [], blocked_future: false, ...over,
  };
}

describe("OpportunitySheet", () => {
  it("mostra a ficha e registra a candidatura com plataforma e observações", async () => {
    vi.spyOn(api, "opportunity").mockResolvedValue(detail());
    const update = vi.spyOn(api, "updateTracking").mockResolvedValue(detail({
      tracking: { status: "enviada", applied_at: "2026-12-07T13:00:00+00:00", applied_via_source: "t_a",
        applied_via_name: "Fonte A (TESTE)", original_url: "https://vagas.exemplo.invalid/7", followup_url: "",
        notes: "Obs TESTE", updated_at: null },
    }));
    const changed = vi.fn();
    render(<OpportunitySheet id={7} onChanged={changed} />);
    expect(await screen.findByText("R$ 3.000 a R$ 4.000")).toBeTruthy();
    expect(screen.getByText("Fonte A (TESTE)", { selector: "dd" })).toBeTruthy();
    expect(screen.queryByText("Abrir anúncio")).toBeNull(); // vaga de TESTE não tem link clicável
    fireEvent.click(screen.getByRole("button", { name: "Já me candidatei" }));
    fireEvent.change(screen.getByLabelText(/Observações/), { target: { value: "Obs TESTE" } });
    fireEvent.click(screen.getByRole("button", { name: "Registrar candidatura" }));
    await waitFor(() => expect(changed).toHaveBeenCalled());
    const body = update.mock.calls[0][1];
    expect(body).toMatchObject({ status: "enviada", applied_via_source: "t_a", notes: "Obs TESTE" });
    expect(body.applied_at).toMatch(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/);
    expect(await screen.findByText(/Candidatura enviada em/)).toBeTruthy();
  });

  it("exclusão individual pede confirmação", async () => {
    vi.spyOn(api, "opportunity").mockResolvedValue(detail());
    const del = vi.spyOn(api, "deleteOpportunity").mockResolvedValue({ deleted: 1 });
    const gone = vi.fn();
    render(<OpportunitySheet id={7} onDeleted={gone} />);
    fireEvent.click(await screen.findByRole("button", { name: "Excluir do histórico…" }));
    expect(del).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Excluir" }));
    await waitFor(() => expect(gone).toHaveBeenCalled());
    expect(del).toHaveBeenCalledWith(7, true);
  });
});
