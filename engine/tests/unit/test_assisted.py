"""Modo assistido: links de busca e importação de vaga. Rede 100% simulada; vagas FICTÍCIAS (TESTE).

Regra central testada: o app nunca faz requisição a uma plataforma em modo assistido (LinkedIn, Gupy…).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_ats import FakeApis, client

from job_radar.api.server import create_app
from job_radar.assisted import links
from job_radar.assisted.importer import ImportIn, ImportService, detect_source
from job_radar.db import repositories as repo
from job_radar.intel.service import IntelService
from job_radar.pipeline.engine import SearchEngine

TERM = "Desenvolvedor Python Júnior"
BARUERI, REMOTE = links.Place("Barueri", "SP"), links.Place()


@pytest.mark.parametrize(("pid", "place", "url"), [
    ("gupy", BARUERI, "https://portal.gupy.io/job-search/term=Desenvolvedor%20Python%20J%C3%BAnior&city=Barueri"
                      "&state=S%C3%A3o%20Paulo"),
    ("gupy", REMOTE, "https://portal.gupy.io/job-search/term=Desenvolvedor%20Python%20J%C3%BAnior"
                     "&workplaceTypes[]=remote"),
    ("indeed", BARUERI, "https://br.indeed.com/jobs?q=Desenvolvedor+Python+J%C3%BAnior&l=Barueri%2C+SP&fromage=7&radius=50"),
    ("indeed", REMOTE, "https://br.indeed.com/jobs?q=Desenvolvedor+Python+J%C3%BAnior&l=Remoto&fromage=7"),
    ("vagas_com", BARUERI, "https://www.vagas.com.br/vagas-de-desenvolvedor-python-junior-em-barueri"),
    ("vagas_com", REMOTE, "https://www.vagas.com.br/vagas-de-desenvolvedor-python-junior-home-office"),
    ("catho", BARUERI, "https://www.catho.com.br/vagas/desenvolvedor-python-junior/barueri-sp/"),
    ("catho", REMOTE, "https://www.catho.com.br/vagas/desenvolvedor-python-junior/home-office/"),
    ("infojobs", BARUERI, "https://www.infojobs.com.br/vagas-de-emprego-desenvolvedor+python+junior-em-barueri,-sp.aspx"),
    ("infojobs", REMOTE, "https://www.infojobs.com.br/vagas-de-emprego-desenvolvedor+python+junior-trabalho-home-office.aspx"),
    ("remotar", REMOTE, "https://remotar.com.br/search/jobs?q=Desenvolvedor+Python+J%C3%BAnior"),
    ("linkedin", BARUERI, "https://www.linkedin.com/jobs/search/?keywords=Desenvolvedor%20Python%20J%C3%BAnior"
                          "&f_E=1%2C2&f_TPR=r604800&location=Barueri%2C%20S%C3%A3o%20Paulo%2C%20Brasil&distance=25"),
])
def test_link_formats_match_the_ones_checked_in_the_browser(pid, place, url):
    assert links.PLATFORMS[pid].build(TERM, place) == url


def test_remotar_only_remote_and_geekhunter_fixed_link():
    rows = links.build("remotar", [TERM], [BARUERI, REMOTE])
    assert [lk["place"] for lk in rows[0]["links"]] == ["Remoto"]
    assert links.build("geekhunter", [TERM], [BARUERI]) == []
    assert links.PLATFORMS["geekhunter"].fixed_url.startswith("https://www.geekhunter.com/")


@pytest.mark.parametrize(("url", "sid"), [
    ("https://www.linkedin.com/jobs/view/123", "linkedin"), ("https://br.linkedin.com/jobs/view/1", "linkedin"),
    ("https://empresa.gupy.io/job/abc", "gupy"), ("https://job-boards.greenhouse.io/x/jobs/1", "greenhouse"),
    ("https://github.com/backend-br/vagas/issues/1", "github_vagas"), ("https://carreiras.empresa.com.br/v/1", "manual"),
    ("https://notlinkedin.com/x", "manual"),
])
def test_detect_source(url, sid):
    assert detect_source(url) == sid


def test_import_rejects_bad_link():
    with pytest.raises(ValueError, match="link completo"):
        ImportIn(url="linkedin.com/jobs/1", title="Vaga TESTE")


@pytest.fixture()
def env(config, db):
    apis = FakeApis()
    eng = SearchEngine(db, config, http_factory=lambda s: client(apis), intel=IntelService(db, config, demo=lambda: False))
    eng.start_background()
    yield eng, apis, ImportService(config, eng.intel, eng)
    eng.shutdown(timeout=5)


DESC = ("Responsabilidades\nDesenvolver APIs REST em Python e escrever testes automatizados.\n"
        "Requisitos\nPython, SQL e Git.\nHíbrido. CLT.")


def test_import_from_assisted_platform_never_touches_it(env):
    eng, apis, imp = env
    res = imp.import_job(ImportIn(url="https://www.linkedin.com/jobs/view/999", title="Desenvolvedor Python Júnior TESTE",
                                  company="Empresa Fora da Lista", location="Barueri, SP", description=DESC))
    assert res["source_id"] == "linkedin" and res["assisted"]
    assert not res["official"]["found"] and "não está na lista" in res["official"]["message"]
    opp = eng.opportunity(res["opportunity_id"])
    assert opp["activity_state"] == "nao_verificada"
    assert "não acessa LinkedIn" in " ".join(opp["activity_evidence"])
    eng.revalidate(res["opportunity_id"])  # "Revalidar" também não acessa
    assert apis.seen == []
    assert eng.opportunity(res["opportunity_id"])["activity_state"] == "nao_verificada"


def test_import_finds_official_version_in_company_board(env, config, db):
    eng, apis, imp = env
    xp = next(c.id for c in config.list_companies() if c.company == "XP Inc.")
    repo.company_set_board(db, xp, "greenhouse", "teste", verified=True)
    res = imp.import_job(ImportIn(url="https://www.linkedin.com/jobs/view/555", title="[TESTE] Desenvolvedor Python Júnior",
                                  company="XP Inc.", location="São Paulo - SP", description=DESC))
    assert res["official"]["found"] and res["official"]["source_id"] == "greenhouse"
    opp = eng.opportunity(res["opportunity_id"])
    assert opp["best_source_id"] == "greenhouse" and opp["best_url"].startswith("https://job-boards.greenhouse.io/")
    assert opp["activity_state"] == "ativa_confirmada"
    assert {s["source_id"] for s in opp["sources"]} == {"greenhouse", "linkedin"}
    assert all("linkedin" not in u for u in apis.seen)  # só a API oficial foi consultada


def test_import_twice_updates_same_opportunity(env):
    _eng, _apis, imp = env
    data = ImportIn(url="https://www.indeed.com/viewjob?jk=1&utm_source=x", title="Analista de QA Júnior TESTE",
                    company="Empresa Teste", description=DESC)
    assert imp.import_job(data)["opportunity_id"] == imp.import_job(data)["opportunity_id"]


def test_api_links_and_import(config, db):
    eng = SearchEngine(db, config, http_factory=lambda s: client(FakeApis()),
                       intel=IntelService(db, config, demo=lambda: False))
    eng.start_background()
    try:
        c = TestClient(create_app(config, "t", engine=eng))
        h = {"X-JobRadar-Token": "t"}
        data = c.get("/api/assisted/links", headers=h).json()
        ids = {p["id"] for p in data["platforms"]}
        assert {"linkedin", "gupy", "indeed", "catho", "infojobs", "vagas_com", "remotar", "geekhunter"} <= ids
        assert "Remoto" in data["places"] and data["terms"] > 0
        gupy = next(p for p in data["platforms"] if p["id"] == "gupy")
        assert gupy["rows"][0]["links"][0]["url"].startswith("https://portal.gupy.io/job-search/term=")
        first = gupy["rows"][0]["links"][0]
        assert first["opened_at"] is None and first["key"].startswith("gupy|")
        assert c.post("/api/assisted/opened", headers=h, json={"key": first["key"]}).status_code == 200
        again = c.get("/api/assisted/links", headers=h).json()
        gupy2 = next(p for p in again["platforms"] if p["id"] == "gupy")
        assert gupy2["rows"][0]["links"][0]["opened_at"]
        bad = c.post("/api/assisted/import", headers=h, json={"url": "nada", "title": "x TESTE"})
        assert bad.status_code == 422
        ok = c.post("/api/assisted/import", headers=h, json={
            "url": "https://empresa.gupy.io/job/abc", "title": "Estágio em Desenvolvimento TESTE", "company": "Empresa Teste",
            "location": "Osasco, SP", "description": DESC}).json()
        assert ok["source_name"] == "Gupy" and ok["opportunity"]["activity_state"] == "nao_verificada"
    finally:
        eng.shutdown(timeout=5)


def test_opened_links_are_remembered_for_seven_days(db, config):
    from job_radar.db import assisted_repo

    key = links.link_key("linkedin", "Estágio Backend", "Barueri")
    assert config.assisted_opened() == {}
    when = config.mark_assisted_opened(key)
    assert config.assisted_opened() == {key: when}
    with db.tx() as c:  # marca com mais de 7 dias some
        c.execute("UPDATE assisted_opened SET opened_at = '2000-01-01T00:00:00+00:00'")
    assert assisted_repo.opened_recent(db) == {}
