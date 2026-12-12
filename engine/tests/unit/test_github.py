"""Conector dos repositórios de vagas no GitHub. Rede 100% simulada; issues FICTÍCIAS (TESTE) no formato real
da API REST do GitHub (conferido em 07/12/2026)."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime

import httpx
import pytest

from job_radar.connectors.base import Query
from job_radar.connectors.github import MAX_AGE_DAYS, GitHubConnector, headers, parse_title, to_posting
from job_radar.intel.service import IntelService
from job_radar.net.errors import RateLimited
from job_radar.net.http import HttpClient, HttpSettings
from job_radar.pipeline.engine import SearchEngine

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
BODY = ("## Descrição da vaga\nDesenvolver APIs REST em Python e escrever testes automatizados.\n\n"
        "## Requisitos\n- Python\n- SQL\n- Git\n\n## Contratação\nCLT\n")


def issue(n, title, created="2026-12-01T10:00:00Z", labels=(), state="open", pr=False):
    d = {"number": n, "title": title, "state": state, "created_at": created, "body": BODY,
         "html_url": f"https://github.com/teste/vagas/issues/{n}", "user": {"login": "autor-teste"},
         "labels": [{"name": lb} for lb in labels]}
    if pr:
        d["pull_request"] = {"url": "x"}
    return d


class FakeGitHub:
    def __init__(self, issues=None, limited=False):
        self.issues = issues if issues is not None else [
            issue(3, "[Remoto] Desenvolvedor Python Júnior TESTE na Empresa Teste", labels=["Júnior", "CLT", "Remoto"]),
            issue(2, "PR que não é vaga TESTE", pr=True),
            issue(1, "[São Paulo] Dev Backend TESTE @ Outra Teste", created="2026-08-01T10:00:00Z"),
        ]
        self.limited = limited
        self.seen: list[httpx.Request] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(req)
        if self.limited:
            return httpx.Response(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1796659254"},
                                  json={"message": "API rate limit exceeded"})
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        parts = req.url.path.strip("/").split("/")  # repos/{o}/{r}/issues[/{n}]
        if len(parts) == 5:
            found = next((i for i in self.issues if str(i["number"]) == parts[4]), None)
            return httpx.Response(200, json=found) if found else httpx.Response(404, json={})
        return httpx.Response(200, json=self.issues)


def client(api) -> HttpClient:
    async def no_sleep(_s: float) -> None:
        return None

    return HttpClient(HttpSettings(requests_per_second_per_host=1000.0), transport=httpx.MockTransport(api),
                      sleep=no_sleep)


def collect(api, page=1):
    async def go():
        async with client(api) as http:
            return await GitHubConnector(lambda: ["teste/vagas"], now=lambda: NOW).collect(
                Query(term="teste/vagas", extra={"repo": "teste/vagas"}), page, http)
    return asyncio.run(go())


def test_parse_title():
    assert parse_title("[Remoto] Desenvolvedor Python Júnior na Empresa X") == (
        "Desenvolvedor Python Júnior", "Remoto", "Empresa X")
    assert parse_title("[São Paulo/SP] [Híbrido] Back-end Developer @ Empresa Y") == (
        "Back-end Developer", "São Paulo/SP · Híbrido", "Empresa Y")
    assert parse_title("Analista de QA") == ("Analista de QA", "", "")
    # formatos vistos nos repositórios reais em 07/12/2026 (nomes trocados por TESTE)
    assert parse_title("[São Paulo] Dev Full Stack Sênior [Empresa TESTE]") == (
        "Dev Full Stack Sênior", "São Paulo", "Empresa TESTE")
    assert parse_title("[Remoto] Full-Stack Sênior @EmpresaTESTE")[2] == "EmpresaTESTE"


def test_only_place_labels_become_location():
    p = to_posting("teste/vagas", issue(9, "[Valinhos/SP] Dev TESTE", labels=["ASP", "CI/CD", "🏢 Presencial", "⚖️ PJ",
                                                                             "Valinhos/SP"]))
    assert p.location == "Valinhos/SP · Presencial"


def test_collect_skips_pull_requests_and_old_issues():
    api = FakeGitHub()
    res = collect(api)
    assert [p.source_job_id for p in res.postings] == ["teste/vagas#3"]
    p = res.postings[0]
    assert (p.title, p.company) == ("Desenvolvedor Python Júnior TESTE", "Empresa Teste")
    assert "Remoto" in p.location and "Rótulos no GitHub: Júnior, CLT, Remoto" in p.description
    assert not res.has_more  # a página tinha issue com mais de MAX_AGE_DAYS: não precisa da próxima
    q = api.seen[-1].url.params
    assert (q["state"], q["sort"], q["direction"], q["per_page"]) == ("open", "created", "desc", "100")
    assert MAX_AGE_DAYS == 60


def test_pagination_only_while_issues_are_recent():
    full = [issue(i, f"Vaga {i} TESTE", created="2026-12-05T10:00:00Z") for i in range(100, 0, -1)]
    assert collect(FakeGitHub(full)).has_more
    assert not collect(FakeGitHub(full), page=5).has_more  # teto de páginas


def test_token_goes_only_in_header(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "token-de-teste")
    api = FakeGitHub()
    collect(api)
    req = api.seen[-1]
    assert req.headers["Authorization"] == "Bearer token-de-teste"
    assert "token-de-teste" not in str(req.url)
    monkeypatch.delenv("GITHUB_TOKEN")
    assert "Authorization" not in headers()


def test_rate_limit_is_not_reported_as_blocked():
    with pytest.raises(RateLimited, match="cota de consultas acabou.*GITHUB_TOKEN"):
        collect(FakeGitHub(limited=True))


def test_validate_by_issue_state():
    api = FakeGitHub([issue(5, "Aberta TESTE"), issue(6, "Fechada TESTE", state="closed")])
    conn = GitHubConnector()

    async def go():
        async with client(api) as http:
            return [await conn.validate(f"https://github.com/teste/vagas/issues/{n}", "", http) for n in (5, 6, 7)]
    states = [v.state for v in asyncio.run(go())]
    assert states == ["ativa_confirmada", "expirada", "link_invalido"]


def test_engine_ends_github_source_with_clear_message_when_quota_is_over(config, db):
    for s in ("greenhouse", "lever", "ashby"):
        config.set_source_enabled(s, False)
    api = FakeGitHub(limited=True)
    eng = SearchEngine(db, config, http_factory=lambda s: client(api), intel=IntelService(db, config, demo=lambda: False))
    eng.start_background()
    try:
        eng.start()
        end = time.monotonic() + 15
        while eng.snapshot()["run"]["status"] != "done" and time.monotonic() < end:
            time.sleep(0.03)
        src = next(s for s in eng.snapshot()["sources"] if s["id"] == "github_vagas")
        assert src["status"] == "erro" and "cota" in src["last_error"]
    finally:
        eng.shutdown(timeout=5)


def test_foreign_postings_are_skipped():
    api = FakeGitHub([issue(8, "[Cidade do México, México] Engineer TESTE na Empresa Teste"),
                      issue(7, "[Nova Lima, Brasil] Dev Júnior TESTE na Empresa Teste")])
    assert [p.source_job_id for p in collect(api).postings] == ["teste/vagas#7"]
