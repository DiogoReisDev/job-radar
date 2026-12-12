"""Programathor, Nube e CIEE (Etapa 6, item 5) + Trampos, Coodesh e Cia de Estágios em modo assistido.

Rede 100% simulada; respostas no formato real de cada site (conferido em 07/12/2026) com dados FICTÍCIOS (TESTE).
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from job_radar.assisted import links
from job_radar.assisted.importer import detect_source
from job_radar.connectors.base import Query
from job_radar.connectors.ciee import CieeConnector
from job_radar.connectors.ciee import to_posting as ciee_posting
from job_radar.connectors.nube import NubeConnector, wanted
from job_radar.connectors.programathor import ProgramathorConnector, parse_list
from job_radar.net.http import HttpClient, HttpSettings


def client(handler) -> HttpClient:
    async def no_sleep(_s: float) -> None:
        return None

    return HttpClient(HttpSettings(requests_per_second_per_host=1000.0, max_attempts=1),
                      transport=httpx.MockTransport(handler), sleep=no_sleep)


def run(coro_fn, handler):
    async def go():
        async with client(handler) as http:
            return await coro_fn(http)
    return asyncio.run(go())


# ------------------------------------------------------------------ Programathor

def card(job_id: int, title: str, level: str, place: str = "Remoto", badge: str = "") -> str:
    icons = "".join(f"<span><i class='{icon}'></i>{text}</span>" for icon, text in (
        ("fa fa-briefcase", "Empresa Teste"), ("fas fa-map-marker-alt", place), ("fa fa-building", "Startup"),
        ("far fa-chart-bar", level), ("far fa-file-alt", "CLT")))
    tags = "".join(f"<span class='tag-list background-gray'>{t}</span>" for t in ("Python", "SQL"))
    return (f'\n<div class="cell-list ">\n  <a href="/jobs/{job_id}-vaga-teste">\n<div class="row">'
            f'<div class="cell-list-content"><h3 class="text-24 line-height-30">{badge}{title}'
            f"<span class=\"new-label\">NOVA</span></h3><div class='cell-list-content-icon'>{icons}</div>"
            f"<div>{tags}</div></div></div>\n</a>  </div>")


PT_PAGE1 = ("<html><body>" + card(101, "Desenvolvedor Python Júnior TESTE", "Júnior")
            + card(102, "Dev Backend Sênior TESTE", "Sênior")
            + card(103, "Dev Júnior TESTE", "Júnior", "Lisboa, Portugal")
            + card(104, "Dev Python Júnior TESTE", "Júnior", "São Paulo  (Presencial)",
                   '<span class="presential-only-badge text-14">📍 PRESENCIAL</span> ')
            + '<a href="/jobs/page/2">2</a></body></html>')
PT_DETAIL = ('<html><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",'
             '"title":"Desenvolvedor Python Júnior TESTE","description":"<h3>O que nós buscamos</h3><p>APIs em Python '
             'e testes automatizados.</p>","datePosted":"2026-12-01","validThrough":"2027-01-01T10:00:00-03:00",'
             '"hiringOrganization":{"@type":"Organization","name":"Empresa Teste"}}</script></html>')


class FakeProgramathor:
    def __init__(self):
        self.seen: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(req.url.path)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /admin/\nDisallow: /user/\n")
        if req.url.path == "/jobs":
            return httpx.Response(200, text=PT_PAGE1)
        if req.url.path == "/jobs/page/2":
            return httpx.Response(200, text="<html>sem vagas</html>")
        if req.url.path.startswith("/jobs/10"):
            return httpx.Response(200, text=PT_DETAIL)
        return httpx.Response(404)


def test_programathor_parses_list_cards():
    cards = parse_list(PT_PAGE1)
    assert [c["id"] for c in cards] == ["101", "102", "103", "104"]
    assert cards[0]["title"] == "Desenvolvedor Python Júnior TESTE"  # selo "NOVA" fora do título
    assert cards[3]["title"] == "Dev Python Júnior TESTE"  # selo "PRESENCIAL" fora do título
    assert cards[3]["location"] == "São Paulo (Presencial)"
    assert (cards[0]["company"], cards[0]["level"], cards[0]["contract"], cards[0]["tags"]) == (
        "Empresa Teste", "Júnior", "CLT", ["Python", "SQL"])


def test_programathor_collect_details_only_non_senior_and_filters_abroad():
    api = FakeProgramathor()
    res = run(lambda http: ProgramathorConnector().collect(Query(term="todas"), 1, http), api)
    assert [p.source_job_id for p in res.postings] == ["101", "102", "104"]  # Portugal fora
    assert res.has_more is True
    junior, senior = res.postings[0], res.postings[1]
    assert "APIs em Python" in junior.description and junior.posted_at == "2026-12-01"
    assert senior.raw["detail"] is False and "Nível: Sênior" in senior.description
    assert "/jobs/102-vaga-teste" not in api.seen and "/jobs/103-vaga-teste" not in api.seen  # sem detalhe à toa
    last = run(lambda http: ProgramathorConnector().collect(Query(term="todas"), 2, http), api)
    assert last.postings == [] and last.has_more is False


# ------------------------------------------------------------------ Nube

def nube_rec(job_id: int, area: str, sub: str = "", tipo: str = "Vaga de Estágio", destaque: bool = False,
             local: str = "São Paulo | SP") -> dict:
    view = {"destaque": destaque, "subtitulo": area if destaque else "", "tipo_vaga": tipo,
            "url": f"/detalhes-vaga/{job_id}/vaga-de-estagio-teste", "titulo": ("Empresa Teste" if destaque else area)
            + f" - {job_id}", "local": local, "bolsa_valor": "R$ 1.500,00", "id_vaga": job_id}
    return {"view": view, "vaga": {"id_vaga": job_id, "regex_filtro": f"|{area}|{sub}|Estagio|Sao Paulo|SP"}}


NUBE_LIST = {"status": 200, "mensagem": "Dados das vagas.", "param": {"dict_por_id_vaga": {
    "empresa_1": {"filtro": None},
    "501": nube_rec(501, "Tecnologia da Informacao", "Desenvolvimento"),
    "502": nube_rec(502, "Administrativa"),
    "503": nube_rec(503, "Tecnologia da Informacao", tipo="Vaga de Aprendiz"),
    "504": nube_rec(504, "Analise de Dados", destaque=True, local="São Caetano do Sul | SP<br>Híbrido"),
}}}


def nube_detail(job_id: int, valid="2027-01-01 00:00:00", home=False, hybrid=False) -> dict:
    jp = {"@context": "https://schema.org/", "@type": "JobPosting", "title": "Tecnologia da Informação",
          "datePosted": "2026-12-01", "validThrough": valid,
          "description": "<p>Atividades:</p><span>desenvolver APIs em Python (TESTE)</span>",
          "hiringOrganization": {"@type": "Organization", "name": "Nube - Estagiários e Aprendizes"}}
    sch = f'\n<script type="application/ld+json">\n{json.dumps(jp, ensure_ascii=False)}\n</script>\n'
    return {"status": 200, "param": {"id_vaga": job_id, "_jobposting_sch": sch, "vaga_home_office": home,
                                     "vaga_hibrida": hybrid}}


class FakeNube:
    def __init__(self, details=None):
        self.details = details or {"501": nube_detail(501), "504": nube_detail(504, hybrid=True)}
        self.seen: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /estudantes/gestor/\n")
        if req.url.path == "/api/portal/buscar_listagem_vagas":
            return httpx.Response(200, json=NUBE_LIST)
        if req.url.path == "/api/portal/buscar-detalhes-vaga/json":
            d = self.details.get(req.url.params.get("id_vaga"))
            return httpx.Response(200, json=d) if d else httpx.Response(500, text="<html>erro</html>")
        return httpx.Response(404)


def test_nube_keeps_only_tech_internships():
    recs = NUBE_LIST["param"]["dict_por_id_vaga"]
    assert [k for k, v in recs.items() if "vaga" in v and wanted(v)] == ["501", "504"]


def test_nube_collect_builds_postings_from_list_and_detail():
    api = FakeNube()
    res = run(lambda http: NubeConnector().collect(Query(term="x"), 1, http), api)
    assert res.has_more is False
    a, b = res.postings
    assert a.title == "Estágio em Tecnologia da Informacao (cód. 501)" and a.company == ""  # Nube esconde a empresa
    assert a.location == "São Paulo, SP" and a.posted_at == "2026-12-01"
    assert "desenvolver APIs em Python" in a.description and "Subárea informada pelo Nube: Desenvolvimento" in a.description
    assert b.company == "Empresa Teste" and b.title == "Estágio em Analise de Dados (cód. 504)"  # vaga em destaque
    assert b.location == "São Caetano do Sul, SP (Híbrido)"
    assert not any("id_vaga=502" in u or "id_vaga=503" in u for u in api.seen)  # sem detalhe fora do filtro


def test_nube_validate():
    conn, url = NubeConnector(), "https://www.nube.com.br/detalhes-vaga/{}/vaga-de-estagio-teste"
    api = FakeNube({"501": nube_detail(501), "505": nube_detail(505, valid="2026-01-01 00:00:00")})
    assert run(lambda http: conn.validate(url.format(501), "x", http), api).state == "ativa_confirmada"
    assert run(lambda http: conn.validate(url.format(505), "x", http), api).state == "expirada"
    gone = run(lambda http: conn.validate(url.format(999), "x", http), api)
    assert gone.state == "nao_confirmada" and "sai do ar" in gone.evidence[0]


# ------------------------------------------------------------------ CIEE

def ciee_vaga(code: int, area="Informática", nivel="SU", empresa="EMPRESA TESTE LTDA") -> dict:
    return {"codigoVaga": code, "tipoVaga": "ESTAGIO", "nomeEmpresa": empresa, "areaAtuacao": None,
            "areaProfissional": area, "bolsaAuxilio": 1550, "tipoAuxilioBolsa": "Mensal",
            "beneficios": [{"codigo": 65, "beneficio": "Recesso Remunerado", "valor": 0}],
            "descricao": "Desenvolvimento de programas de computador (TESTE)",
            "local": {"cidade": "Barueri", "uf": "SP"}, "horarioEntrada": "09:00:00", "horarioSaida": "15:00:00",
            "atividades": ["Auxiliar no desenvolvimento de sistemas", "Executar testes funcionais"],
            "requisitos": {"semestreInicio": 3, "semestreFinal": 8, "escolas": None}, "nivelEscolar": nivel}


class FakeCiee:
    def __init__(self):
        self.seen: list[httpx.Request] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.seen.append(req)
        if req.url.path == "/robots.txt":
            return httpx.Response(404, json={"status": 404})  # api.ciee.org.br não tem robots.txt
        p = req.url.params
        if p.get("codigoVaga"):
            content = [ciee_vaga(int(p["codigoVaga"]))] if p["codigoVaga"] == "7001" else []
            return httpx.Response(200, json={"content": content, "totalPages": 1, "last": True})
        page = int(p["page"])
        content = [ciee_vaga(7001 - page), ciee_vaga(6990, "Informática - TÉC.", "TE", "  ")]
        return httpx.Response(200, json={"content": content, "totalPages": 2, "last": page == 1})


def test_ciee_posting_fields():
    p = ciee_posting(ciee_vaga(7001))
    assert p.title == "Estágio em Informática (cód. 7001)" and p.company == "EMPRESA TESTE LTDA"
    assert p.location == "Barueri, SP" and p.url == "https://portal.ciee.org.br/quero-uma-vaga/?codigoVaga=7001"
    assert "ciee.app/login?codigoVagaPortal=7001" in (p.apply_url or "")
    for part in ("Atividades:", "- Executar testes funcionais", "Ensino superior, do 3º ao 8º semestre",
                 "Bolsa-auxílio: R$ 1.550,00 (mensal)", "Horário: 09:00 às 15:00", "Benefícios: Recesso Remunerado"):
        assert part in p.description
    tec = ciee_posting(ciee_vaga(6990, "Informática - TÉC.", "TE", "  "))
    assert tec.title == "Estágio técnico em Informática (cód. 6990)" and tec.company == ""


def test_ciee_collect_pages_by_area_and_validate():
    api, conn = FakeCiee(), CieeConnector()
    q = conn.build_queries(None, None)[0]  # type: ignore[arg-type]
    assert q.extra == {"area": 18}
    first = run(lambda http: conn.collect(q, 1, http), api)
    assert (first.has_more, first.total_pages, len(first.postings)) == (True, 2, 2)
    req = next(r for r in api.seen if r.url.path.endswith("/publicadas"))
    assert req.url.params["idAreaProfissional"] == "18" and req.url.params["page"] == "0"
    assert run(lambda http: conn.collect(q, 2, http), api).has_more is False
    url = "https://portal.ciee.org.br/quero-uma-vaga/?codigoVaga={}"
    assert run(lambda http: conn.validate(url.format(7001), "x", http), api).state == "ativa_confirmada"
    assert run(lambda http: conn.validate(url.format(1), "x", http), api).state == "expirada"


# ------------------------------------------------------------------ assistidas novas

def test_assisted_links_for_trampos_coodesh_and_cia():
    barueri, remote = links.Place("Barueri", "SP"), links.Place()
    assert links.PLATFORMS["trampos"].build("Estágio Python", barueri) == \
        "https://trampos.co/oportunidades/?tr=Est%C3%A1gio%20Python&lc=Barueri"
    assert links.PLATFORMS["trampos"].build("Estágio Python", remote) == \
        "https://trampos.co/oportunidades/?tr=Est%C3%A1gio%20Python"
    rows = links.build("coodesh", ["Estágio Python"], [barueri, remote])
    assert rows == [{"term": "Estágio Python", "links": [
        {"place": "Todos os locais", "url": "https://coodesh.com/jobs?search=Est%C3%A1gio%20Python",
         "key": "coodesh|Estágio Python|Todos os locais"}]}]
    assert links.build("cia_estagios", ["x"], [barueri]) == []
    assert links.PLATFORMS["cia_estagios"].fixed_url.startswith("https://www.ciadeestagios.com.br/")


@pytest.mark.parametrize(("url", "sid"), [
    ("https://www.nube.com.br/detalhes-vaga/1/x", "nube"), ("https://portal.ciee.org.br/quero-uma-vaga/?codigoVaga=1", "ciee"),
    ("https://www.ciadeestagios.com.br/vagas/empresa/", "cia_estagios"), ("https://trampos.co/oportunidades/1", "trampos"),
    ("https://coodesh.com/pt/jobs/x-1", "coodesh"), ("https://programathor.com.br/jobs/1-x", "programathor"),
])
def test_detect_new_sources(url, sid):
    assert detect_source(url) == sid
