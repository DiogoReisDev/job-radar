// Tela "Outras plataformas" (modo assistido). Dados FICTÍCIOS (TESTE).
import { describe, expect, it } from "vitest";
import type { ImportResult, OpportunityDetail } from "../api/types";
import { importMessage, listNames, titleFor } from "./AssistedPage";

const form = { url: "https://www.linkedin.com/jobs/view/1", title: "", company: "", location: "", description: "" };

describe("titleFor", () => {
  it("usa o cargo digitado", () => {
    expect(titleFor({ ...form, title: "  Dev Python TESTE " })).toBe("Dev Python TESTE");
  });
  it("sem cargo, usa a primeira linha do texto colado", () => {
    expect(titleFor({ ...form, description: "\n\nAnalista de QA Júnior TESTE\nEmpresa Teste\n" })).toBe("Analista de QA Júnior TESTE");
  });
  it("sem nada, fica vazio", () => {
    expect(titleFor(form)).toBe("");
  });
});

function result(over: Partial<ImportResult>): ImportResult {
  return { opportunity_id: 1, source_id: "linkedin", source_name: "LinkedIn Jobs", assisted: true,
    official: { found: false, message: "Empresa Teste não está na lista.", source_id: null, url: null },
    opportunity: {} as OpportunityDetail, ...over };
}

describe("importMessage", () => {
  it("plataforma assistida avisa que o app não abre o link", () => {
    const m = importMessage(result({}));
    expect(m).toContain("Importada (LinkedIn Jobs).");
    expect(m).toContain("O app não abre esse link");
    expect(m).toContain("não está na lista");
  });
  it("versão oficial encontrada", () => {
    const m = importMessage(result({ official: { found: true, message: "Versão oficial encontrada no quadro de Empresa Teste.",
      source_id: "greenhouse", url: "https://job-boards.greenhouse.io/teste/jobs/1" } }));
    expect(m).toContain("Versão oficial encontrada");
    expect(m).toContain("conferida na fonte oficial");
    expect(m).not.toContain("O app não abre");
  });
});

describe("listNames", () => {
  it("junta os nomes com vírgula e 'e' no último", () => {
    expect(listNames([])).toBe("");
    expect(listNames(["Gupy"])).toBe("Gupy");
    expect(listNames(["Gupy", "Trampos", "Coodesh"])).toBe("Gupy, Trampos e Coodesh");
  });
});
