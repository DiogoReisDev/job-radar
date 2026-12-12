// Mensagens da descoberta de quadros. Dados FICTÍCIOS (TESTE).
import { describe, expect, it } from "vitest";
import type { DiscoverResult } from "../api/types";
import { boardUrl } from "../labels";
import { discoverMessage } from "./CompaniesPage";

const company = { id: 1, company: "Empresa Teste", ats: "desconhecido" as const, board: "", enabled: true,
  verified_at: null, created_at: "2026-12-07T00:00:00+00:00" };

function result(over: Partial<DiscoverResult>): DiscoverResult {
  return { company, applied: null, candidate: null, found: [], tried: ["empresateste"], problems: [], ...over };
}

describe("discoverMessage", () => {
  it("quadro aplicado", () => {
    const m = discoverMessage(result({ applied: { ats: "greenhouse", board: "empresateste", jobs: 3 } }));
    expect(m).toBe("Empresa Teste: quadro encontrado e verificado — Greenhouse “empresateste” (3 vagas agora).");
  });
  it("candidato pede conferência", () => {
    const m = discoverMessage(result({ candidate: { ats: "lever", board: "empresa", jobs: 1 } }));
    expect(m).toContain("Lever “empresa” (1 vaga agora)");
    expect(m).toContain("Confira");
  });
  it("nada encontrado cita os nomes tentados e quadro vazio", () => {
    const m = discoverMessage(result({ found: [{ ats: "greenhouse", board: "empresateste", jobs: 0 }] }));
    expect(m).toContain("“empresateste”");
    expect(m).toContain("existe, mas está sem vagas");
  });
});

describe("boardUrl", () => {
  it("monta o link público do quadro", () => {
    expect(boardUrl("ashby", "nubank")).toBe("https://jobs.ashbyhq.com/nubank");
    expect(boardUrl("gupy", "x")).toBeNull();
  });
});
