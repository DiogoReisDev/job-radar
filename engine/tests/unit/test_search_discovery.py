"""Buscador (D4): descoberta de quadros de ATS por API de busca + vagas pela API oficial do ATS.

Rede 100% simulada (formato da Brave Search API e das APIs dos ATS); dados FICTÍCIOS (TESTE).
"""

from __future__ import annotations

import asyncio

import httpx
import pytest
from profiles_teste import filled_profile
from test_ats import FakeApis, client

from job_radar.connectors import registry
from job_radar.connectors.base import ConnectorError
from job_radar.connectors.search_discovery import (
    SearchDiscoveryConnector,
    board_from_url,
    build_query,
    provider_ready,
)
from job_radar.settings.models import AppSettings, Profile


def run(fn, api):
    async def go():
        async with client(api) as http:
            return await fn(http)
    return asyncio.run(go())


class FakeSearch(FakeApis):
    def __init__(self, urls: list[str], status: int = 200):
        super().__init__()
        self.urls, self.status, self.queries, self.keys = urls, status, [], []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.search.brave.com":
            if req.url.path == "/robots.txt":
                return httpx.Response(404)
            self.queries.append(req.url.params.get("q"))
            self.keys.append(req.headers.get("X-Subscription-Token"))
            if self.status != 200:
                return httpx.Response(self.status, json={"error": "TESTE"})
            return httpx.Response(200, json={"web": {"results": [{"url": u, "title": "TESTE"} for u in self.urls]}})
        return super().__call__(req)


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("SEARCH_API_KEY", "chave-TESTE")
    monkeypatch.setenv("SEARCH_API_PROVIDER", "brave")


def test_board_from_url():
    assert board_from_url("greenhouse", "https://job-boards.greenhouse.io/teste/jobs/123") == "teste"
    assert board_from_url("greenhouse", "https://boards.greenhouse.io/embed/job_app?for=Teste&token=1") == "teste"
    assert board_from_url("greenhouse", "https://job-boards.greenhouse.io/embed/jobs/123") is None
    u = "123e4567-e89b-12d3-a456-426614174000"
    assert board_from_url("lever", f"https://jobs.lever.co/empresa-x/{u}") == "empresa-x"
    assert board_from_url("lever", "https://jobs.lever.co/empresa-x") is None  # só a página do quadro: sem vaga
    assert board_from_url("ashby", f"https://jobs.ashbyhq.com/Empresa/{u}/application") == "empresa"
    assert board_from_url("lever", f"https://evil.example/{u}") is None


def test_query_has_levels_roles_and_no_personal_data():
    p = Profile(search_terms=["Desenvolvedor Python Júnior", "Estágio QA"], positive_keywords=[],
                seniorities=["estagio", "junior"])
    q = build_query("lever", p)
    assert q.startswith("site:jobs.lever.co (estágio OR intern OR júnior OR junior)")
    assert '"Desenvolvedor Python"' in q and "QA" in q and "Barueri" not in q and "Osasco" not in q


def test_without_key_the_source_is_not_offered(monkeypatch):
    monkeypatch.delenv("SEARCH_API_KEY", raising=False)
    assert not provider_ready()


def test_collect_reads_only_new_boards_from_official_api(key):
    urls = ["https://job-boards.greenhouse.io/teste/jobs/1", "https://job-boards.greenhouse.io/teste/jobs/2",
            "https://job-boards.greenhouse.io/ja-cadastrada/jobs/9", "https://job-boards.greenhouse.io/sumiu/jobs/3",
            "https://exemplo.invalid/qualquer"]
    api = FakeSearch(urls)
    conn = SearchDiscoveryConnector(lambda: {("greenhouse", "ja-cadastrada")})
    q = next(q for q in conn.build_queries(filled_profile(), AppSettings()) if q.extra["ats"] == "greenhouse")
    res = run(lambda http: conn.collect(q, 1, http), api)
    assert res.postings and all(p.raw["discovered_by"] == "buscador" for p in res.postings)
    assert api.keys == ["chave-TESTE"] and len(api.queries) == 1
    assert not any("ja-cadastrada" in u for u in api.seen)  # quadro já na tela Empresas não é lido de novo
    assert any("/boards/sumiu/" in u for u in api.seen)  # quadro inexistente (404) é ignorado sem erro


def test_rejected_key_is_a_clear_error(key):
    conn = SearchDiscoveryConnector()
    q = conn.build_queries(filled_profile(), AppSettings())[0]
    with pytest.raises(ConnectorError, match="SEARCH_API_KEY"):
        run(lambda http: conn.collect(q, 1, http), FakeSearch([], status=401))


def test_registry_includes_search_only_with_key(config, monkeypatch, key):
    assert any(c.id == "buscador" for c in registry.available_connectors(config))
    monkeypatch.delenv("SEARCH_API_KEY")
    assert not any(c.id == "buscador" for c in registry.available_connectors(config))
