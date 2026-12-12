import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, errorMessage, resetTokenForTests, TOKEN_HEADER } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
  resetTokenForTests();
  delete window.pywebview;
});

describe("errorMessage", () => {
  it("formata erros de validação do pydantic", () => {
    const body = { detail: [{ loc: ["body", "fit_bands"], msg: "faixas decrescentes" }] };
    expect(errorMessage(422, body)).toBe("fit_bands: faixas decrescentes");
  });
  it("usa a mensagem do servidor quando é texto", () => {
    expect(errorMessage(404, { detail: "Currículo 3 não encontrado." })).toBe("Currículo 3 não encontrado.");
  });
});

describe("request", () => {
  it("envia o token da janela no cabeçalho e trata 204", async () => {
    window.pywebview = { api: { get_token: () => Promise.resolve("tok-teste") } };
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(api.deleteResume(1)).resolves.toBeUndefined();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/resumes/1");
    expect(init.headers[TOKEN_HEADER]).toBe("tok-teste");
  });

  it("transforma falha de rede em ApiError legível", async () => {
    window.pywebview = { api: { get_token: () => Promise.resolve("t") } };
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const err = await api.status().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.message).toMatch(/núcleo do Job Radar/);
  });
});
