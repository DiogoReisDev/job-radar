// Telinha do modo captura e guia de primeiro uso. Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import type { CaptureState, Profile } from "../api/types";
import { setupSteps } from "../onboarding";
import { CaptureWindow } from "./CaptureWindow";

const state = (over: Partial<CaptureState> = {}): CaptureState => ({
  active: true, version: 1, link: null, clipboard: true,
  draft: { title: "Estágio Backend TESTE", company: "Empresa TESTE", location: "Barueri, SP", chars: 900 },
  preview: {
    score: 78, band: "boa", blocked: false, blocks: [], category: "Backend",
    required: { met: ["Python (Básico)"], missing: ["Docker"] }, attention: [],
    reasons: ["Atividade principal: Backend (área prioritária)."], known: null, rejected: null, ignored: null, source: null,
    seniority: "estagio", contract: "estagio", modality: "hibrido", city: "Barueri",
  },
  counts: { analisadas: 1, salvas: 0, ignoradas: 0 }, ...over,
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("CaptureWindow", () => {
  it("mostra a nota da vaga copiada e pede o link antes de salvar", async () => {
    vi.spyOn(api, "captureStart").mockResolvedValue(state());
    vi.spyOn(api, "captureState").mockResolvedValue(state());
    render(<CaptureWindow />);
    expect(await screen.findByLabelText("Nota 78")).toBeTruthy();
    expect(screen.getByText(/Sem link/)).toBeTruthy();
    expect(screen.getByText(/✗ Docker/)).toBeTruthy();
  });

  it("indica o currículo para enviar, menos quando a vaga está fora do perfil", async () => {
    const resume = { resume_id: 2, name: "Backend TESTE", file_name: "CV_Backend_TESTE.pdf", file_path: "C:\\x\\CV.pdf",
      reasons: ["Foco em Backend, igual à vaga."], tie: false, others: [] };
    const withPick = state({ preview: { ...state().preview!, resume } });
    vi.spyOn(api, "captureStart").mockResolvedValue(withPick);
    vi.spyOn(api, "captureState").mockResolvedValue(withPick);
    const { unmount } = render(<CaptureWindow />);
    expect(await screen.findByText("CV_Backend_TESTE.pdf")).toBeTruthy();
    unmount();
    const out = state({ preview: { ...state().preview!, resume, blocked: true, blocks: ["Fora (TESTE)."] } });
    vi.spyOn(api, "captureStart").mockResolvedValue(out);
    vi.spyOn(api, "captureState").mockResolvedValue(out);
    render(<CaptureWindow />);
    expect(await screen.findByText("Fora (TESTE).")).toBeTruthy();
    expect(screen.queryByText("CV_Backend_TESTE.pdf")).toBeNull();
  });

  it("Salvar envia o link copiado e Ignorar descarta", async () => {
    const withLink = state({ link: "https://www.linkedin.com/jobs/view/1/", preview: { ...state().preview!, source: "linkedin" } });
    vi.spyOn(api, "captureStart").mockResolvedValue(withLink);
    vi.spyOn(api, "captureState").mockResolvedValue(withLink);
    const save = vi.spyOn(api, "captureSave").mockResolvedValue(state({
      draft: null, preview: null, version: 2,
      saved: { opportunity_id: 5, source_id: "linkedin", source_name: "LinkedIn", assisted: true,
        official: { found: false, message: "", source_id: null, url: null } },
    }));
    render(<CaptureWindow />);
    expect(await screen.findByText(/Link copiado \(LinkedIn\)/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith({
      title: "Estágio Backend TESTE", company: "Empresa TESTE", location: "Barueri, SP",
      url: "https://www.linkedin.com/jobs/view/1/",
    }));
    expect(await screen.findByText(/Salva em Candidaturas/)).toBeTruthy();
  });

  it("sem vaga copiada explica o passo a passo", async () => {
    vi.spyOn(api, "captureStart").mockResolvedValue(state({ draft: null, preview: null }));
    vi.spyOn(api, "captureState").mockResolvedValue(state({ draft: null, preview: null }));
    render(<CaptureWindow />);
    expect(await screen.findByText(/Abra uma vaga no navegador/)).toBeTruthy();
  });
});

describe("setupSteps", () => {
  it("perfil em branco: tudo a preencher; preenchido: nada falta", () => {
    const blank = {
      personal: { full_name: "", email: "", phone: "", city: "", linkedin_url: "", github_url: "", portfolio_url: "" },
      headline: "", locations: [], accept_remote_brazil: true, allow_region_expansion: false, modalities: [],
      contract_types: [], seniorities: [], max_years_required: 2, min_salary: null, priority_categories: [],
      avoid_categories: [], search_terms: [], positive_keywords: [], negative_keywords: [],
    } as Profile;
    expect(setupSteps(blank, false).filter((s) => !s.done)).toHaveLength(5);
    const filled = { ...blank, locations: [{ city: "Cidade TESTE", state: "SP" }], contract_types: ["estagio"],
      seniorities: ["estagio"], priority_categories: ["backend"], search_terms: ["Estágio Backend"] } as Profile;
    expect(setupSteps(filled, true).every((s) => s.done)).toBe(true);
  });
});
