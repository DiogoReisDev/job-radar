// Aviso depois de importar um currículo de arquivo. Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { emptyResumeData, type ResumeImportOut } from "../api/types";
import { ImportNotice } from "./ResumesPage";

function info(over: Partial<ResumeImportOut["resume"]> = {}): ResumeImportOut {
  return {
    resume: { id: 3, name: "CV TESTE", data: emptyResumeData(), is_primary: false,
      created_at: "2026-12-12T00:00:00+00:00", updated_at: "2026-12-12T00:00:00+00:00", ...over },
    warnings: ["Todas as tecnologias entraram como \"Básico\" (TESTE)."],
    found: { tecnologias: 4, experiencias: 1, formacoes: 0 },
  };
}

afterEach(cleanup);

describe("ImportNotice", () => {
  it("mostra o que foi encontrado, os avisos e pede para tornar principal", () => {
    const close = vi.fn();
    render(<ImportNotice info={info()} onClose={close} />);
    expect(screen.getByText(/4 tecnologias · 1 experiências · 0 formações/)).toBeTruthy();
    expect(screen.getByText(/entraram como "Básico"/)).toBeTruthy();
    expect(screen.getByText(/Tornar principal/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Fechar aviso" }));
    expect(close).toHaveBeenCalled();
  });

  it("versão principal não pede para tornar principal", () => {
    render(<ImportNotice info={info({ is_primary: true })} onClose={() => {}} />);
    expect(screen.queryByText(/Tornar principal/)).toBeNull();
  });
});
