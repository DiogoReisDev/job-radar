"""Conectores Greenhouse, Lever e Ashby + descoberta de quadros.

Rede 100% simulada (httpx.MockTransport) com respostas no formato real das APIs (conferido em 07/12/2026).
Empresas e vagas FICTÍCIAS (TESTE).
"""

from __future__ import annotations

import asyncio
import json
import time

import httpx
import pytest

from job_radar.connectors.ats import AshbyConnector, GreenhouseConnector, LeverConnector, is_brazil_or_open
from job_radar.connectors.base import Query
from job_radar.connectors.discovery import BoardDiscovery, DiscoveryError, slug_candidates
from job_radar.db import repositories as repo
from job_radar.intel.service import IntelService
from job_radar.net.errors import RobotsDisallowed
from job_radar.net.http import HttpClient, HttpSettings
from job_radar.pipeline.engine import EngineError, SearchEngine

DESC = ("<h3>Responsabilidades</h3><p>Desenvolver APIs REST em Python com testes automatizados e revisão de código "
        "para o time de produto.</p><h3>Requisitos</h3><ul><li>Python, SQL e Git</li></ul>")


def gh_job(i, title, loc, **kw):
    return {"id": i, "title": title, "location": {"name": loc}, "company_name": "Empresa Teste",
            "absolute_url": f"https://job-boards.greenhouse.io/teste/jobs/{i}", "updated_at": "2026-12-01T10:00:00-03:00",
            "first_published": "2026-11-30T09:00:00-03:00", "content": DESC.replace("<", "&lt;").replace(">", "&gt;"),
            "departments": [{"name": "Engenharia"}], "offices": [], **kw}


def lever_job(uid, title, location, country="BR", commitment="Full Time", workplace="hybrid"):
    return {"id": uid, "text": title, "country": country, "workplaceType": workplace, "createdAt": 1764500000000,
            "categories": {"location": location, "allLocations": [location], "commitment": commitment, "team": "Eng"},
            "hostedUrl": f"https://jobs.lever.co/teste/{uid}", "applyUrl": f"https://jobs.lever.co/teste/{uid}/apply",
            "description": DESC, "lists": [{"text": "Diferenciais", "content": "<li>Docker</li>"}], "additional": ""}


def ashby_job(uid, title, location, country, secondary=(), listed=True, employment="FullTime"):
    def addr(c, city):
        return {"postalAddress": {"addressCountry": c, "addressLocality": city}}

    return {"id": uid, "title": title, "location": location, "address": addr(country, location),
            "secondaryLocations": [{"location": n, "address": addr(c, n)} for n, c in secondary],
            "isListed": listed, "isRemote": False, "workplaceType": "Hybrid", "employmentType": employment,
            "publishedAt": "2026-12-02T20:01:41.050+00:00", "descriptionHtml": DESC,
            "jobUrl": f"https://jobs.ashbyhq.com/teste/{uid}", "applyUrl": f"https://jobs.ashbyhq.com/teste/{uid}/application",
            "compensation": {"compensationTierSummary": "R$ 4.000 – R$ 5.000"}, "shouldDisplayCompensationOnJobPostings": True}


U1, U2, U3 = ("0f8fad5b-d9cb-469f-a165-70867728950e", "7c9e6679-7425-40de-944b-e07fc1f90ae7",
              "16fd2706-8baf-433b-82eb-8c7fada847da")

GH_JOBS = [gh_job(1, "[TESTE] Desenvolvedor Python Júnior", "São Paulo, SP"),
           gh_job(2, "[TESTE] Senior Engineer", "Ciudad de México"),
           gh_job(3, "[TESTE] Analista de QA Júnior", "Remote")]


class FakeApis:
    """Simula as três APIs (e os robots.txt reais: Greenhouse e Lever liberam; Ashby responde 401)."""

    def __init__(self):
        self.gh = {"teste": GH_JOBS, "vazio": []}
        self.lever = {"teste": [lever_job(U1, "[TESTE] Estágio em Desenvolvimento", "São Paulo", commitment="Intern"),
                                lever_job(U2, "[TESTE] Backend Developer", "Lisbon", country="PT")]}
        self.ashby = {"teste": [ashby_job(U1, "[TESTE] Engenheira de Software Júnior", "Miami", "United States",
                                          secondary=[("São Paulo", "Brazil")]),
                                ashby_job(U2, "[TESTE] Software Engineer", "Ciudad de México", "Mexico"),
                                ashby_job(U3, "[TESTE] Vaga oculta", "São Paulo", "Brazil", listed=False)]}
        self.seen: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(str(req.url))
        host, path = req.url.host, req.url.path
        if path == "/robots.txt":
            if host == "api.ashbyhq.com":
                return httpx.Response(401, text="Unauthorized")
            return httpx.Response(200, text="User-agent: *\nDisallow: /embed/\n")
        parts = path.strip("/").split("/")
        if host == "boards-api.greenhouse.io":  # /v1/boards/{b}/jobs[/{id}]
            jobs = self.gh.get(parts[2])
            if jobs is None:
                return httpx.Response(404, json={"status": 404})
            if len(parts) == 5:
                job = next((j for j in jobs if str(j["id"]) == parts[4]), None)
                return httpx.Response(200, json=job) if job else httpx.Response(404, json={})
            return httpx.Response(200, json={"jobs": jobs, "meta": {"total": len(jobs)}})
        if host == "api.lever.co":  # /v0/postings/{b}[/{id}]
            jobs = self.lever.get(parts[2])
            if jobs is None:
                return httpx.Response(404, json={"ok": False})
            if len(parts) == 4:
                job = next((j for j in jobs if j["id"] == parts[3]), None)
                return httpx.Response(200, json=job) if job else httpx.Response(404, json={})
            skip, limit = int(req.url.params.get("skip", 0)), int(req.url.params.get("limit", 100))
            return httpx.Response(200, json=jobs[skip:skip + limit])
        if host == "api.ashbyhq.com":  # /posting-api/job-board/{b}
            jobs = self.ashby.get(parts[2])
            if jobs is None:
                return httpx.Response(404, json={})
            return httpx.Response(200, json={"apiVersion": "1", "jobs": jobs})
        return httpx.Response(404)


def client(apis: FakeApis) -> HttpClient:
    async def no_sleep(_s: float) -> None:
        return None

    return HttpClient(HttpSettings(requests_per_second_per_host=1000.0), transport=httpx.MockTransport(apis),
                      sleep=no_sleep)


def run(coro):
    return asyncio.run(coro)


def collect(conn, board="teste", page=1, apis=None):
    apis = apis or FakeApis()

    async def go():
        async with client(apis) as http:
            return await conn.collect(Query(term="Empresa Teste", extra={"board": board}), page, http)

    return run(go())


# ---------------------------------------------------------------- local

@pytest.mark.parametrize(("texts", "countries", "expected"), [
    (["São Paulo, SP"], None, True), (["Barueri - SP"], None, True), (["Brasil"], None, True),
    (["Remote"], None, True), ([""], None, True), (["LATAM (remoto)"], None, True),
    (["Ciudad de México"], None, False), (["Miami", "Palo Alto"], None, False), (["Lisbon"], ["PT"], False),
    (["Miami", "São Paulo"], ["United States", "Brazil"], True), (["Remote"], ["BR"], True),
    (["Porto Alegre, RS"], None, True),
])
def test_brazil_filter(texts, countries, expected):
    assert is_brazil_or_open(texts, countries) is expected


# ---------------------------------------------------------------- coleta

def test_greenhouse_collects_brazil_and_unescapes_html():
    r = collect(GreenhouseConnector(lambda: []))
    assert [p.title for p in r.postings] == ["[TESTE] Desenvolvedor Python Júnior", "[TESTE] Analista de QA Júnior"]
    p = r.postings[0]
    assert p.source_job_id == "teste:1" and p.url == p.apply_url == "https://job-boards.greenhouse.io/teste/jobs/1"
    assert p.description.startswith("<h3>Responsabilidades") and p.posted_at == "2026-11-30T09:00:00-03:00"
    assert p.company == "Empresa Teste" and r.total_pages == 1 and not r.has_more


def test_lever_pages_filters_country_and_marks_internship():
    apis = FakeApis()
    many = [lever_job(f"00000000-0000-0000-0000-{i:012d}", f"[TESTE] Vaga {i}", "São Paulo") for i in range(130)]
    apis.lever["grande"] = many
    first = collect(LeverConnector(lambda: []), "grande", 1, apis)
    second = collect(LeverConnector(lambda: []), "grande", 2, apis)
    assert len(first.postings) == 100 and first.has_more and first.total_pages is None
    assert len(second.postings) == 30 and not second.has_more
    r = collect(LeverConnector(lambda: []))
    assert [p.title for p in r.postings] == ["[TESTE] Estágio em Desenvolvimento"]  # Lisboa ficou de fora
    p = r.postings[0]
    assert "Tipo de contratação: Estágio" in p.description and "Diferenciais" in p.description
    assert p.location == "São Paulo · Híbrido" and p.posted_at.startswith("2025-11-30")
    assert p.apply_url.endswith("/apply")


def test_ashby_uses_brazilian_location_and_skips_unlisted():
    r = collect(AshbyConnector(lambda: []))
    assert [p.title for p in r.postings] == ["[TESTE] Engenheira de Software Júnior"]
    p = r.postings[0]
    assert p.location == "São Paulo · Híbrido" and "R$ 4.000" in p.description
    assert p.apply_url.endswith("/application")


def test_connectors_build_one_query_per_company_board():
    conn = GreenhouseConnector(lambda: [("XP Teste", "xpteste"), ("Sem quadro", "")])
    qs = conn.build_queries(None, None)  # type: ignore[arg-type]
    assert [(q.term, q.extra) for q in qs] == [("XP Teste", {"board": "xpteste"})]


# ---------------------------------------------------------------- robots e validação

def test_ashby_official_api_allowed_despite_robots_401_but_other_hosts_are_not():
    apis = FakeApis()

    async def go():
        async with client(apis) as http:
            assert await http.allowed("https://api.ashbyhq.com/posting-api/job-board/teste")

    run(go())

    def other(req):
        return httpx.Response(401) if req.url.path == "/robots.txt" else httpx.Response(200, json={})

    async def go2():
        async with HttpClient(transport=httpx.MockTransport(other)) as http:
            with pytest.raises(RobotsDisallowed):
                await http.get("https://api.exemplo.invalid/x")

    run(go2())


def test_validate_through_official_apis():
    apis = FakeApis()

    async def go():
        async with client(apis) as http:
            gh, lv, ab = GreenhouseConnector(lambda: []), LeverConnector(lambda: []), AshbyConnector(lambda: [])
            return [
                (await gh.validate("https://job-boards.greenhouse.io/teste/jobs/1", "", http)).state,
                (await gh.validate("https://job-boards.greenhouse.io/teste/jobs/99", "", http)).state,
                (await lv.validate(f"https://jobs.lever.co/teste/{U1}", "", http)).state,
                (await lv.validate(f"https://jobs.lever.co/teste/{U3}", "", http)).state,
                (await ab.validate(f"https://jobs.ashbyhq.com/teste/{U1}", "", http)).state,
                (await ab.validate(f"https://jobs.ashbyhq.com/teste/{U3}", "", http)).state,  # não listada
                (await ab.validate(f"https://jobs.ashbyhq.com/sumiu/{U1}", "", http)).state,
            ]

    assert run(go()) == ["ativa_confirmada", "expirada", "ativa_confirmada", "expirada", "ativa_confirmada",
                         "expirada", "link_invalido"]


# ---------------------------------------------------------------- descoberta

def test_slug_candidates():
    assert slug_candidates("XP Inc.") == ["xpinc", "xp"]
    assert slug_candidates("CI&T")[0] == "ciandt"
    assert slug_candidates("BTG Pactual") == ["btgpactual", "btg-pactual", "btg"]
    assert slug_candidates("Itaú") == ["itau"]


def test_discover_applies_full_name_board_and_verifies(config, db):
    apis = FakeApis()
    apis.gh["empresateste"] = GH_JOBS
    apis.gh["mercado"] = GH_JOBS  # só parte do nome: pode ser outra empresa
    disc = BoardDiscovery(config, lambda s: client(apis))
    cid = config.create_company(_company("Empresa Teste")).id
    out = run(disc.discover(cid))
    assert out["applied"] == {"ats": "greenhouse", "board": "empresateste", "jobs": 3}
    assert out["company"].ats == "greenhouse" and out["company"].verified_at

    mid = config.create_company(_company("Mercado Teste")).id
    out = run(disc.discover(mid))
    assert out["applied"] is None and out["candidate"]["board"] == "mercado"
    assert out["company"].ats == "desconhecido"

    nid = config.create_company(_company("Ninguém Teste")).id
    out = run(disc.discover(nid))
    assert out["applied"] is None and out["candidate"] is None and out["tried"]

    assert run(disc.verify(cid))["jobs"] == 3
    repo.company_update(db, nid, "Ninguém Teste", "lever", "naoexiste", True)
    with pytest.raises(DiscoveryError, match="não existe"):
        run(disc.verify(nid))
    with pytest.raises(DiscoveryError, match="Greenhouse, Lever ou Ashby"):
        run(disc.verify(mid))


def _company(name):
    from job_radar.settings.models import CompanyIn

    return CompanyIn(company=name)


# ---------------------------------------------------------------- motor de ponta a ponta

def wait_for(pred, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return
        time.sleep(0.03)
    raise AssertionError("condição não atingida a tempo")


def test_engine_searches_registered_company_boards(config, db):
    apis = FakeApis()
    for sid in ("github_vagas", "programathor", "nube", "ciee", "himalayas"):  # só os ATS neste teste
        config.set_source_enabled(sid, False)
    eng = SearchEngine(db, config, http_factory=lambda s: client(apis), intel=IntelService(db, config, demo=lambda: False))
    eng.start_background()
    try:
        with pytest.raises(EngineError, match="Empresas"):  # nenhuma empresa tem quadro ainda
            eng.start()
        cid = next(c.id for c in config.list_companies() if c.company == "Nubank")
        repo.company_set_board(db, cid, "ashby", "teste", verified=True)
        gid = next(c.id for c in config.list_companies() if c.company == "XP Inc.")
        repo.company_set_board(db, gid, "greenhouse", "teste", verified=True)
        run_id = eng.start()
        wait_for(lambda: eng.snapshot()["run"]["status"] == "done")
        snap = eng.snapshot()
        assert {s["id"]: s["status"] for s in snap["sources"]} == {"greenhouse": "concluida", "ashby": "concluida"}
        assert snap["totals"]["collected"] == 3
        view = eng.opportunities(run_id)
        opps = view["main"] + view["secondary"]
        assert len(opps) == 3 and all(o["activity_state"] == "ativa_confirmada" for o in opps)  # a listagem confirma
        assert {o["company"] for o in opps} == {"Empresa Teste", "Nubank"}
        assert not any("/validate" in u or "job-boards" in u for u in apis.seen)  # sem requisição extra de validação
    finally:
        eng.shutdown(timeout=5)


def test_sources_seed_marks_ats_as_implemented(config):
    impl = {s.id for s in config.list_sources() if s.implemented}
    assert impl == {"greenhouse", "lever", "ashby", "github_vagas", "manual", "linkedin", "gupy", "indeed", "vagas_com",
                    "geekhunter", "remotar", "infojobs", "catho", "programathor", "nube", "ciee", "himalayas", "buscador",
                    "trampos", "coodesh", "cia_estagios"}
    assert {s.id for s in config.list_sources() if s.mode == "assisted"} >= {"trampos", "coodesh", "cia_estagios"}


def test_fixture_payloads_are_json_serializable():
    json.dumps([GH_JOBS, FakeApis().lever, FakeApis().ashby])


@pytest.mark.parametrize(("raw", "board"), [
    ("xpinc", "xpinc"), ("https://job-boards.greenhouse.io/xpinc/jobs/123", "xpinc"),
    ("boards.greenhouse.io/stone", "stone"), ("https://jobs.lever.co/ciandt/", "ciandt"),
    ("https://jobs.ashbyhq.com/nubank", "nubank"), ("https://api.ashbyhq.com/posting-api/job-board/nubank", "nubank"),
    ("https://boards-api.greenhouse.io/v1/boards/vtex/jobs", "vtex"), ("  neon  ", "neon"),
])
def test_clean_board_accepts_links(raw, board):
    from job_radar.connectors.ats import clean_board

    assert clean_board(raw) == board
