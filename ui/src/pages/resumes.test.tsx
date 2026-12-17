// Aviso depois de importar um currículo de arquivo. Dados FICTÍCIOS (TESTE).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";
import { emptyResumeData, type ResumeImportOut, type ResumePick as Pick } from "../api/types";
import { ResumePick } from "../components/ResumePick";
import { FileCard, ImportNotice } from "./ResumesPage";

function info(over: Partial<ResumeImportOut["resume"]> = {}): ResumeImportOut {
  return {
    resume: { id: 3, name: "CV TESTE", data: emptyResumeData(), is_primary: false,
      created_at: "2026-12-12T00:00:00+00:00", updated_at: "2026-12-12T00:00:00+00:00", file: null, inferred_focus: [], ...over },
    warnings: ["Todas as tecnologias entraram como \"Básico\" (TESTE)."],
    found: { tecnologias: 4, experiencias: 1, formacoes: 0 },
  };
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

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

const FILE = { name: "CV_TESTE.pdf", path: "C:\\dados\\curriculos\\CV_TESTE.pdf", size: 10, added_at: null, missing: false };

describe("FileCard", () => {
  it("sem arquivo: anexa o PDF escolhido", async () => {
    const attach = vi.spyOn(api, "attachResumeFile").mockResolvedValue(info({ file: FILE }).resume);
    const changed = vi.fn();
    render(<FileCard resume={info().resume} onChanged={changed} />);
    const input = screen.getByLabelText("Arquivo para enviar deste currículo");
    fireEvent.change(input, { target: { files: [new File(["%PDF-TESTE"], "CV TESTE.pdf")] } });
    await waitFor(() => expect(attach).toHaveBeenCalledWith(3, "CV TESTE.pdf", btoa("%PDF-TESTE")));
    await waitFor(() => expect(changed).toHaveBeenCalled());
  });

  it("com arquivo: renomeia sem mexer na extensão e avisa quando o nome é recusado", async () => {
    const rename = vi.spyOn(api, "renameResumeFile").mockRejectedValue(new Error("Esse nome é reservado pelo Windows."));
    render(<FileCard resume={info({ file: FILE }).resume} onChanged={() => {}} />);
    fireEvent.change(screen.getByLabelText(/Nome do arquivo/), { target: { value: "CON" } });
    fireEvent.click(screen.getByRole("button", { name: "Renomear" }));
    expect(await screen.findByText(/reservado pelo Windows/)).toBeTruthy();
    expect(rename).toHaveBeenCalledWith(3, "CON");
  });

  it("arquivo apagado por fora: pede para anexar de novo", () => {
    render(<FileCard resume={info({ file: { ...FILE, missing: true } }).resume} onChanged={() => {}} />);
    expect(screen.getByText(/não está mais na pasta/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Copiar caminho" })).toBeNull();
  });
});

describe("ResumePick", () => {
  const pick: Pick = { resume_id: 3, name: "QA TESTE", file_name: "CV_TESTE.pdf", file_path: FILE.path, tie: false,
    reasons: ["Foco em QA e testes, igual à vaga."], others: [] };

  it("mostra o arquivo, o motivo e copia o caminho", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<ResumePick pick={pick} />);
    expect(screen.getByText("CV_TESTE.pdf")).toBeTruthy();
    expect(screen.getByText(/igual à vaga/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Copiar caminho" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(FILE.path));
    expect(await screen.findByText(/Caminho copiado/)).toBeTruthy();
  });

  it("sem arquivos anexados explica como ligar a indicação", () => {
    render(<ResumePick pick={null} />);
    expect(screen.getByText(/anexe o PDF ou Word/)).toBeTruthy();
  });
});
