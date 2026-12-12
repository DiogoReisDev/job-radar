"""Himalayas (Etapa 6, item 6): vagas remotas abertas ao Brasil pela API pública.

Rede 100% simulada; respostas no formato real da API (conferido em 08/12/2026) com dados FICTÍCIOS (TESTE).
"""

from __future__ import annotations

import asyncio
from urllib.parse import parse_qs

import httpx

from job_radar.assisted.importer import detect_source
from job_radar.connectors.base import Query
from job_radar.connectors.himalayas import HimalayasConnector, location, to_posting
from job_radar.net.http import HttpClient, HttpSettings
from job_radar.settings.models import AppSettings, Profile

GUID = "https://himalayas.app/companies/empresa-teste/jobs/dev-junior-teste"


def job(guid: str = GUID, **kw) -> dict:
    base = {"title": "TESTE Desenvolvedor Python Júnior", "companyName": "Empresa TESTE", "companySlug": "empresa-teste",
            "employmentType": "Full Time", "seniority": ["Entry-level"], "locationRestrictions": ["Brazil"],
            "categories": ["Python-Developer"], "description": "<p>Vaga <b>TESTE</b> com Python e SQL.</p>",
            "excerpt": "Vaga TESTE", "pubDate": 1796699906, "expiryDate": 4102444800,
            "applicationLink": guid, "guid": guid, "minSalary": None, "maxSalary": None}
    return {**base, **kw}


def run(coro_fn, handler):
    async def no_sleep(_s: float) -> None:
        return None

    async def go():
        http = HttpClient(HttpSettings(requests_per_second_per_host=1000.0, max_attempts=1),
                          transport=httpx.MockTransport(handler), sleep=no_sleep)
        async with http:
            return await coro_fn(http)
    return asyncio.run(go())


class FakeApi:
    def __init__(self, jobs: list[dict]):
        self.jobs, self.calls = jobs, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        q = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        self.calls.append(q)
        jobs = [j for j in self.jobs if not q.get("company") or j["companySlug"] == q["company"]]
        return httpx.Response(200, json={"comments": "", "totalCount": len(jobs), "jobs": jobs})


def test_queries_drop_level_words_and_repeat():
    p = Profile(search_terms=["Desenvolvedor Python Júnior", "Desenvolvedor Python Jr.", "Estágio Backend"],
                positive_keywords=[])
    terms = [q.term for q in HimalayasConnector().build_queries(p, AppSettings())]
    assert terms == ["Desenvolvedor Python", "Estágio Backend"]


def test_collect_uses_filters_and_never_pages():
    api = FakeApi([job(), job(guid=GUID + "-2", title="Estágio em Dados", employmentType="Intern")])
    res = run(lambda http: HimalayasConnector().collect(Query(term="Desenvolvedor Python"), 1, http), api)
    assert len(res.postings) == 2 and res.has_more is False
    call = api.calls[0]
    assert call["q"] == "Desenvolvedor Python" and call["country"] == "BR" and call["seniority"] == "Entry-level"
    assert "page" not in call  # o robots.txt do Himalayas bloqueia a paginação


def test_posting_fields():
    p = to_posting(job(employmentType="Contractor", title="Junior Developer"))
    assert p.url == GUID and p.apply_url == GUID and p.company == "Empresa TESTE"
    assert p.location == "Remoto (Brasil)"
    assert "Python e SQL" in p.description and "PJ / prestador" in p.description and "Fonte: Himalayas" in p.description
    assert p.posted_at and p.posted_at.startswith("2026-")
    assert to_posting(job(employmentType="Intern", title="Software Developer")).title == "Software Developer (estágio)"
    assert to_posting(job(employmentType="Intern", title="Estágio Dev")).title == "Estágio Dev"


def test_location_labels():
    assert location(job(locationRestrictions=[])) == "Remoto (qualquer país)"
    assert location(job(locationRestrictions=["Brazil", "Chile"])) == "Remoto (Brasil e outros países)"


def test_validate_found_missing_and_expired():
    api = FakeApi([job(), job(guid=GUID + "-velha", expiryDate=1600000000)])
    conn = HimalayasConnector()
    assert run(lambda http: conn.validate(GUID, "t", http), api).state == "ativa_confirmada"
    assert run(lambda http: conn.validate(GUID + "-sumiu", "t", http), api).state == "expirada"
    assert run(lambda http: conn.validate(GUID + "-velha", "t", http), api).state == "expirada"
    assert run(lambda http: conn.validate("https://himalayas.app/jobs", "t", http), api).state == "nao_confirmada"
    full = FakeApi([job(guid=f"{GUID}-{i}") for i in range(20)])
    assert run(lambda http: conn.validate(GUID + "-x", "t", http), full).state == "nao_confirmada"


def test_import_recognizes_himalayas_links():
    assert detect_source(GUID) == "himalayas"
