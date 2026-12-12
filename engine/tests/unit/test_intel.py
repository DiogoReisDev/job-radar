"""Inteligência de vagas: normalização, deduplicação, validação, confiabilidade, ordenação e cache.

Todos os dados são FICTÍCIOS (TESTE); rede simulada; hosts .invalid.
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from job_radar.connectors.base import CollectResult, Connector, Query, RawPosting
from job_radar.connectors.demo import DemoConnector
from job_radar.db import intel_repo, run_repo
from job_radar.intel import liveness, ranking, reliability
from job_radar.intel.dedupe import similar
from job_radar.intel.normalize import ats_key, canonical_url, normalize, parse_place, parse_seniority, title_norm
from job_radar.intel.service import IntelService
from job_radar.net.http import HttpClient, HttpSettings
from job_radar.pipeline.engine import SearchEngine

LONG = ("Responsabilidades\nDesenvolver APIs REST em Python para o time de produto, com testes automatizados, "
        "revisão de código e documentação. Participar de cerimônias ágeis e apoiar a evolução da arquitetura.\n"
        "Requisitos\nPython, SQL e Git. Conhecimento de bancos relacionais e boas práticas de versionamento.\n")


# ---------------------------------------------------------------- normalização

def test_canonical_url_and_ats_key():
    assert canonical_url("HTTPS://Vagas.Exemplo.invalid/job/12/?utm_source=x&ref=y&id=3#topo") == \
        "https://vagas.exemplo.invalid/job/12?id=3"
    assert ats_key("https://boards.greenhouse.io/teste/jobs/987?gh_src=a") == "greenhouse:teste:987"
    assert ats_key("https://jobs.lever.co/teste/0f8fad5b-d9cb-469f-a165-70867728950e") == \
        "lever:teste:0f8fad5b-d9cb-469f-a165-70867728950e"
    assert ats_key("https://exemplo.invalid/vaga/1") is None


def test_title_and_place_parsing():
    assert title_norm("Desenvolvedor(a) Backend Jr. (Remoto)") == "desenvolvedor backend junior"
    assert parse_seniority("Analista PL/SQL Júnior", "") == "junior"
    assert parse_seniority("Estagiária de QA", "") == "estagio"
    assert parse_seniority("Tech Lead Python", "") == "senior_plus"
    p = parse_place("Alphaville, Barueri - SP", "Dev Python", "Modelo híbrido, 3x por semana no escritório.")
    assert (p.city, p.state, p.modality) == ("Barueri", "SP", "hibrido")
    assert parse_place("", "Backend Engineer", "Remote role. You must reside in Portugal.").remote_abroad


# ---------------------------------------------------------------- deduplicação

def _opp_row(n, **kw):
    return {"id": 1, "title_norm": n.title_norm, "simhash": n.simhash, "city": n.place.city,
            "seniority": n.seniority, **kw}


def test_similarity_merges_only_when_sure():
    a = normalize(title="Desenvolvedor Python Júnior", company="Teste", location="São Paulo - SP", description=LONG,
                  url="https://a.invalid/1")
    b = normalize(title="Desenvolvedor Python Jr", company="Teste", location="São Paulo - SP",
                  description=LONG + "\nBenefícios\nVale-refeição.", url="https://b.invalid/2")
    assert similar(b, _opp_row(a))
    other_level = normalize(title="Desenvolvedor Python Pleno", company="Teste", location="São Paulo - SP",
                            description=LONG, url="https://c.invalid/3")
    assert similar(other_level, _opp_row(a)) is None
    numbered = normalize(title="Desenvolvedor Python Júnior 2", company="Teste", location="São Paulo - SP",
                         description=LONG, url="https://d.invalid/4")
    assert similar(numbered, _opp_row(a)) is None
    other_city = normalize(title="Desenvolvedor Python Júnior", company="Teste", location="Curitiba - PR",
                           description=LONG, url="https://e.invalid/5")
    assert similar(other_city, _opp_row(a)) is None


def test_similarity_does_not_merge_sibling_postings():
    """Casos reais (07/12/2026, dados reescritos como TESTE): a empresa publica vagas irmãs com o mesmo modelo
    de descrição, que são vagas diferentes."""
    def n(title, location):
        return normalize(title=title, company="Teste", location=location, description=LONG, url="https://x.invalid/1")
    ios = n("Analista Desenvolvedor Mobile iOS | Produtos", "São Paulo")
    assert similar(n("Analista Desenvolvedor Mobile Android - Produtos", "São Paulo"), _opp_row(ios)) is None
    camp = n("Auxiliar de Vendas - Campinas/SP", "Campinas, São Paulo, Brasil")
    assert similar(n("Auxiliar de Vendas - Jundiaí/SP", "Jundiaí, São Paulo, Brasil"), _opp_row(camp)) is None
    cuiaba = n("Assessoria de Investimentos", "Cuiabá, Mato Grosso")
    natal = n("Assessoria de Investimentos", "Natal")
    assert similar(natal, _opp_row(cuiaba, location_raw="Cuiabá, Mato Grosso")) is None
    java_c = n("Engenheiro de Software (Java) | Produtos", "São Paulo")
    assert java_c.fingerprint != n("Engenheiro de Software (C#) | Produtos", "São Paulo").fingerprint
    assert natal.fingerprint != n("Assessoria de Investimentos", "Rio Grande do Sul").fingerprint
    assert natal.fingerprint == n("Assessoria de Investimentos (Remoto)", "Natal").fingerprint
    # republicação de verdade continua juntando (mesmas palavras, mesmo local; grafia e acento à parte)
    java = n("Engenheiro de Software Java Senior | Plataforma", "São Paulo")
    assert similar(n("Engenheiro de Software Java Sênior |  Plataforma", "São Paulo, Brazil"),
                   _opp_row(java, location_raw="São Paulo"))


def test_city_from_ats_location_format():
    assert parse_place("Campinas, São Paulo, Brasil", "", "").city == "Campinas"
    p = parse_place("São José do Rio Pardo, São Paulo, Brasil", "", "")
    assert (p.city, p.state) == ("São José do Rio Pardo", "SP")
    assert (parse_place("Cuiabá, Mato Grosso", "", "").state) == "MT"
    assert parse_place("Remoto, Brasil", "", "").city is None
    assert parse_place("Nova Lima, Brasil", "", "").city == "Nova Lima"


# ---------------------------------------------------------------- validação de atividade

PAGE = "<html><body><h1>Desenvolvedor Python Júnior</h1><p>{body}</p>{extra}</body></html>"


@pytest.mark.parametrize(("final", "body", "extra", "state"), [
    ("https://vagas.exemplo.invalid/vaga/1", "Requisitos: Python", '<a>Candidatar-se</a>', "provavelmente_ativa"),
    ("https://vagas.exemplo.invalid/vaga/1", "Esta vaga não está mais disponível.", "", "expirada"),
    ("https://vagas.exemplo.invalid/vagas", "Veja nossas vagas", "", "expirada"),
    ("https://outro-site.invalid/promo", "Promoção", "", "link_invalido"),
    ("https://vagas.exemplo.invalid/vaga/1", "Requisitos: Python", "", "nao_confirmada"),
    ("https://boards.greenhouse.io/x/jobs/1", "Requisitos: Python", "<form><input type=\"file\"></form>",
     "provavelmente_ativa"),
])
def test_liveness_analyze(final, body, extra, state):
    html = PAGE.format(body=body, extra=extra)
    v = liveness.analyze("https://vagas.exemplo.invalid/vaga/1", final, html, "Desenvolvedor Python Júnior")
    assert v.state == state and v.evidence


def test_liveness_jsonld_valid_through():
    future = (datetime.now(UTC) + timedelta(days=20)).date().isoformat()
    past = (datetime.now(UTC) - timedelta(days=2)).date().isoformat()
    ld = '<script type="application/ld+json">{{"@type":"JobPosting","validThrough":"{d}"}}</script>'
    url = "https://vagas.exemplo.invalid/vaga/1"
    html = PAGE.format(body="ok", extra=ld.format(d=future) + "<button>Apply now</button>")
    assert liveness.analyze(url, url, html, "Desenvolvedor Python Júnior").state == "ativa_confirmada"
    html = PAGE.format(body="ok", extra=ld.format(d=past))
    assert liveness.analyze(url, url, html, "Desenvolvedor Python Júnior").state == "expirada"


def test_liveness_check_maps_http_errors():
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(404 if "sumiu" in req.url.path else 403)

    async def go():
        http = HttpClient(HttpSettings(requests_per_second_per_host=100), transport=httpx.MockTransport(handler))
        try:
            gone = await liveness.check("https://exemplo.invalid/sumiu", "Vaga", http)
            blocked = await liveness.check("https://exemplo.invalid/vaga", "Vaga", http)
        finally:
            await http.aclose()
        return gone, blocked

    gone, blocked = asyncio.run(go())
    assert gone.state == "link_invalido"
    assert blocked.state == "nao_confirmada" and "não permitida" in blocked.evidence[0]


def test_age_rule_caps_old_undated_postings():
    old = (datetime.now(UTC) - timedelta(days=60)).isoformat()
    v = liveness.apply_age_rule(liveness.Verdict("provavelmente_ativa", ["ok"]), None, old)
    assert v.state == "nao_confirmada"
    assert liveness.apply_age_rule(liveness.Verdict("provavelmente_ativa"), "2026-12-01", old).state == "provavelmente_ativa"


# ---------------------------------------------------------------- confiabilidade e ordenação

def test_reliability_table():
    recent = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    r = reliability.score(best_kind="ats", all_kinds=["ats"], state="ativa_confirmada", posted_at=recent,
                          has_apply_link=True, company="Teste", description="x" * 300)
    assert r["score"] == 95  # 40 + 35 + 15 + 5
    weak = reliability.score(best_kind="aggregator", all_kinds=["aggregator"], state="nao_confirmada",
                             posted_at=(datetime.now(UTC) - timedelta(days=90)).isoformat(), has_apply_link=False,
                             company="", description="curta")
    assert weak["score"] == 0 and any(i["points"] == -15 for i in weak["items"])


def _o(i, src, fit, rel=50, state="ativa_confirmada", blocked=0):
    return {"id": i, "best_source_id": src, "fit_score": fit, "reliability_score": rel, "activity_state": state,
            "fit_blocked": blocked, "fit_details": {"blocks": ["Motivo teste."]} if blocked else {},
            "posted_at": None, "first_found_at": "2026-12-01T00:00:00+00:00"}


def test_ranking_limits_per_platform_and_explains_secondary():
    opps = [_o(i, "a", 90 - i) for i in range(4)] + [_o(10, "b", 60), _o(11, "b", 40), _o(12, "b", 99, blocked=1),
                                                     _o(13, "b", 95, state="expirada")]
    r = ranking.rank(opps, per_platform=2, min_fit=55, weight_fit=0.7)
    assert [o["id"] for o in r["main"]] == [0, 1, 10]
    reasons = {o["id"]: o["reason"] for o in r["secondary"]}
    assert "limite de 2" in reasons[2] and "abaixo do mínimo" in reasons[11] and reasons[12] == "Motivo teste."
    assert [o["id"] for o in r["discarded"]] == [13]


# ---------------------------------------------------------------- cache HTTP

def test_http_cache_uses_etag(db):
    calls = []

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        calls.append(req.headers.get("If-None-Match"))
        if req.headers.get("If-None-Match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(200, headers={"ETag": '"v1"', "Content-Type": "text/html"}, text="<p>vaga</p>")

    async def go():
        http = HttpClient(HttpSettings(requests_per_second_per_host=100), transport=httpx.MockTransport(handler),
                          cache=intel_repo.SqliteHttpCache(db))
        try:
            first = await http.get("https://exemplo.invalid/vaga/1")
            second = await http.get("https://exemplo.invalid/vaga/1")
        finally:
            await http.aclose()
        return first, second, http.cache_hits

    first, second, hits = asyncio.run(go())
    assert calls == [None, '"v1"'] and hits == 1
    assert first.text == second.text == "<p>vaga</p>" and second.status_code == 200


# ---------------------------------------------------------------- motor + inteligência

def wait_for(pred, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return
        time.sleep(0.03)
    raise AssertionError("condição não atingida a tempo")


@pytest.fixture
def run_engine(db, config):
    created = []

    def make(conns, demo=True):
        intel = IntelService(db, config, demo=lambda: demo)
        eng = SearchEngine(db, config, connectors=lambda: conns, http_factory=lambda s: HttpClient(), intel=intel)
        eng.start_background()
        created.append(eng)
        run_id = eng.start()
        wait_for(lambda: eng.snapshot()["run"]["status"] == "done")
        return eng, run_id

    yield make
    for e in created:
        e.shutdown(timeout=5)


def test_engine_dedupes_across_sources_and_validates(run_engine):
    a = DemoConnector("t_a", "A (TESTE)", pages=2, per_page=3, delay_s=0.01, terms=2)
    b = DemoConnector("t_b", "B (TESTE)", pages=2, per_page=3, delay_s=0.01, terms=2)
    eng, run_id = run_engine([a, b])
    snap = eng.snapshot()
    assert snap["totals"]["collected"] == 24
    assert snap["totals"]["unique"] == 12  # as duas fontes trazem as mesmas vagas fictícias
    view = eng.opportunities(run_id)
    everything = view["main"] + view["secondary"] + view["discarded"]
    assert len(everything) == 12 and all(o["is_test"] for o in everything)
    assert any(o["also_in"] for o in everything)
    assert all(o["activity_state"] != "pendente" for o in everything)
    assert all(o["fit_score"] is not None and o["reliability_score"] is not None for o in everything)
    for o in view["secondary"]:
        assert o["reason"]
    detail = eng.opportunity(everything[0]["id"])
    assert len(detail["sources"]) == 2 and detail["fit_details"]["components"]


def test_test_postings_ignored_outside_demo(run_engine):
    a = DemoConnector("t_a", "A (TESTE)", pages=1, per_page=2, delay_s=0.01, terms=1)
    eng, run_id = run_engine([a], demo=False)
    view = eng.opportunities(run_id)
    assert view["main"] == view["secondary"] == view["discarded"] == []
    assert eng.snapshot()["totals"]["collected"] == 2  # coletadas ficam no histórico, mas não viram oportunidade


class OfficialApi(Connector):
    """Fonte FICTÍCIA tipo ATS: a listagem oficial já confirma que a vaga está aberta."""

    id, name, tier, kind, listing_confirms_active, is_test = "t_ats", "ATS (TESTE)", 1, "ats", True, True

    def build_queries(self, profile, settings):
        return [Query(term="x")]

    async def collect(self, query, page, http):
        return CollectResult([RawPosting(source_job_id="1", title="[TESTE] Desenvolvedor Python Júnior",
                                         company="Empresa Teste", location="Remoto", description=LONG,
                                         url="https://boards.greenhouse.io/teste/jobs/1", is_test=True)])

    async def validate(self, url, title, http):  # não deve ser chamado
        raise AssertionError("listagem oficial não precisa de validação extra")


def test_official_listing_confirms_without_extra_request(run_engine):
    eng, run_id = run_engine([OfficialApi()])
    o = eng.opportunities(run_id)["main"][0]
    assert o["activity_state"] == "ativa_confirmada" and o["reliability_score"] >= 75


def test_history_is_reused_and_rescored_on_profile_change(run_engine, config, db):
    a = DemoConnector("t_a", "A (TESTE)", pages=1, per_page=2, delay_s=0.01, terms=1)
    eng, run1 = run_engine([a])
    first = {o["id"] for k in ("main", "secondary", "discarded") for o in eng.opportunities(run1)[k]}
    eng.clear(run1)
    assert intel_repo.get_opportunity(db, next(iter(first))) is not None  # limpar não apaga o histórico
    run2 = eng.start()
    wait_for(lambda: eng.snapshot()["run"]["status"] == "done")
    view = eng.opportunities(run2)
    second = {o["id"] for k in ("main", "secondary", "discarded") for o in view[k]}
    assert first == second  # mesma vaga = mesma oportunidade

    profile, _ = config.get_profile()
    profile.accept_remote_brazil = False
    config.save_profile(profile)
    after = eng.opportunities(run2)
    remote = [o for k in ("main", "secondary") for o in after[k] if o["modality"] == "remoto"]
    assert all(o in after["secondary"] for o in remote)


def test_revalidate_ignores_cache(run_engine, db):
    a = DemoConnector("t_a", "A (TESTE)", pages=1, per_page=1, delay_s=0.01, terms=1)
    eng, run_id = run_engine([a])
    o = next(o for k in ("main", "secondary", "discarded") for o in eng.opportunities(run_id)[k])
    before = a.calls
    d = eng.revalidate(o["id"])
    assert d["activity_state"] in liveness.ACTIVE_STATES + liveness.DEAD_STATES
    assert run_repo.get_run(db, run_id) is not None and a.calls == before  # revalidar não recoleta


def test_no_opportunity_left_pending_when_source_fails(run_engine):
    a = DemoConnector("t_f", "Falha (TESTE)", pages=3, per_page=3, delay_s=0.01, terms=2, fail_on_page=2)
    eng, run_id = run_engine([a])
    view = eng.opportunities(run_id)
    states = [o["activity_state"] for k in ("main", "secondary", "discarded") for o in view[k]]
    assert states and "pendente" not in states
