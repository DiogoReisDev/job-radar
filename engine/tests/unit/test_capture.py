"""Modo captura: texto copiado → análise sem gravar → salvar só no clique. Páginas e vagas FICTÍCIAS (TESTE)."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_ats import FakeApis, client

from job_radar.api.server import create_app
from job_radar.assisted.importer import ImportService
from job_radar.capture.parse import extract, is_url, looks_like_job
from job_radar.capture.service import CaptureError, CaptureService
from job_radar.db import intel_repo
from job_radar.intel.service import IntelService
from job_radar.pipeline.engine import SearchEngine
from job_radar.settings.models import ResumeData, ResumeIn

# Formato parecido com o Ctrl+A de uma página de vaga do LinkedIn (menus, vaga, rodapé). Tudo fictício.
LINKEDIN_LIKE = """Pular para conteúdo principal
Início
Minha rede
Vagas
Mensagens
3 notificações
Eu
Para negócios
Estágio em Desenvolvimento Backend TESTE
Empresa Fictícia TESTE
Barueri, SP · há 2 dias · Mais de 100 candidaturas
Híbrido · Estágio
Candidatura simplificada
Salvar
Sobre a vaga
Buscamos estagiário para atuar no time de APIs.
Responsabilidades:
- Desenvolver APIs em Python com FastAPI
- Escrever testes automatizados
Requisitos:
- Cursando Análise e Desenvolvimento de Sistemas ou similares
- Conhecimento em Python e SQL
- Git
Benefícios:
- Vale-refeição
Sobre a empresa
Empresa Fictícia TESTE é uma empresa de tecnologia.
Vagas semelhantes
Desenvolvedor Pleno TESTE
"""

GUPY_LIKE = """Empresa Gupy TESTE
Analista de Testes Júnior TESTE
Efetivo
São Paulo - SP
Trabalho remoto
Descrição da vaga
Venha testar nossos produtos.
Responsabilidades e atribuições
Criar casos de teste e automatizar com Selenium.
Requisitos e qualificações
Experiência com testes manuais e automatizados; SQL básico.
Informações adicionais
Plano de saúde.
"""


def test_extract_title_company_location_and_cut_noise():
    d = extract(LINKEDIN_LIKE)
    assert d.title == "Estágio em Desenvolvimento Backend TESTE"
    assert d.company == "Empresa Fictícia TESTE"
    assert d.location == "Barueri, SP · Híbrido"
    assert "Minha rede" not in d.description and "Vagas semelhantes" not in d.description
    assert "Desenvolver APIs em Python" in d.description

    g = extract(GUPY_LIKE)
    assert g.title == "Analista de Testes Júnior TESTE" and g.company == "Empresa Gupy TESTE"
    assert "São Paulo - SP" in g.location


def test_url_and_job_detection():
    assert is_url(" https://www.linkedin.com/jobs/view/123/ ")
    assert not is_url("veja https://exemplo.invalid")
    assert looks_like_job(LINKEDIN_LIKE) and looks_like_job(GUPY_LIKE)
    assert not looks_like_job("senha123") and not looks_like_job("Reunião amanhã às 10h. " * 30)


class FakeClipboard:
    def __init__(self):
        self.seq, self.text = 1, ""

    def copy(self, text: str) -> None:
        self.seq += 1
        self.text = text


@pytest.fixture
def setup(db, config):
    eng = SearchEngine(db, config, http_factory=lambda s: client(FakeApis()),
                       intel=IntelService(db, config, demo=lambda: False))
    eng.start_background()
    importer = ImportService(config, eng.intel, eng)
    clip = FakeClipboard()
    cap = CaptureService(importer, reader=(lambda: clip.seq, lambda: clip.text))
    yield cap, clip, db, eng
    eng.shutdown(timeout=5)


def _count(db) -> int:
    with db.tx() as c:
        return c.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0]


def test_copy_analyzes_without_saving_and_save_needs_link(setup):
    cap, clip, db, _ = setup
    clip.copy("texto copiado antes de ligar")
    cap.start()
    assert cap.poll_once() is False  # o que já estava copiado não conta
    clip.copy(LINKEDIN_LIKE)
    assert cap.poll_once() is True
    st = cap.state()
    assert st["draft"]["title"] == "Estágio em Desenvolvimento Backend TESTE"
    assert 0 <= st["preview"]["score"] <= 100 and st["preview"]["reasons"]
    assert st["preview"]["known"] is None and st["link"] is None
    assert _count(db) == 0  # nada gravado só por analisar
    with pytest.raises(CaptureError, match="Ctrl\\+L"):
        cap.save(st["draft"]["title"], st["draft"]["company"], st["draft"]["location"])
    clip.copy("https://www.linkedin.com/jobs/view/9990001/")
    cap.poll_once()
    assert cap.state()["preview"]["source"] == "linkedin"
    out = cap.save("Estágio em Desenvolvimento Backend TESTE", "Empresa Fictícia TESTE", "Barueri, SP")
    assert _count(db) == 1 and out["saved"]["opportunity_id"] and out["draft"] is None
    assert out["counts"]["salvas"] == 1


def test_ignore_discards_and_known_job_is_flagged(setup):
    cap, clip, db, _ = setup
    cap.start()
    clip.copy(GUPY_LIKE)
    cap.poll_once()
    assert cap.ignore()["draft"] is None and _count(db) == 0
    clip.copy("https://empresa-teste.gupy.io/jobs/123")
    cap.poll_once()
    clip.copy(GUPY_LIKE)
    cap.poll_once()
    cap.save("Analista de Testes Júnior TESTE", "Empresa Gupy TESTE", "São Paulo - SP")
    clip.copy(GUPY_LIKE)  # a mesma vaga de novo
    cap.poll_once()
    known = cap.state()["preview"]["known"]
    assert known and known["status"] == "nova"


def test_non_job_text_and_stopped_mode_are_ignored(setup):
    cap, clip, _, _ = setup
    clip.copy(LINKEDIN_LIKE)
    assert cap.poll_once() is False  # desligado: nem lê
    cap.start()
    clip.copy("Minha senha do banco é TESTE")
    assert cap.poll_once() is False and cap.state()["draft"] is None
    cap.stop()
    assert cap.state()["active"] is False


def test_edit_reanalyzes(setup):
    cap, clip, _, _ = setup
    cap.start()
    clip.copy(LINKEDIN_LIKE)
    cap.poll_once()
    st = cap.edit("Desenvolvedor Sênior TESTE", "Empresa Fictícia TESTE", "Barueri, SP")
    assert st["draft"]["title"] == "Desenvolvedor Sênior TESTE" and st["preview"]["blocked"]


def test_api_flow_and_no_content_in_logs(db, config, caplog):
    eng = SearchEngine(db, config, http_factory=lambda s: client(FakeApis()),
                       intel=IntelService(db, config, demo=lambda: False))
    eng.start_background()
    try:
        c = TestClient(create_app(config, "t", engine=eng))
        h = {"X-JobRadar-Token": "t"}
        assert c.post("/api/capture/window", headers=h).status_code == 409  # sem janela no navegador
        with caplog.at_level(logging.DEBUG):
            st = c.post("/api/capture/text", headers=h, json={"text": LINKEDIN_LIKE}).json()
        assert st["active"] and st["preview"]["score"] >= 0
        assert c.post("/api/capture/text", headers=h, json={"text": "oi"}).status_code == 400
        bad = c.post("/api/capture/save", headers=h, json={"title": "x"})
        assert bad.status_code == 400 and "Ctrl+L" in bad.json()["detail"]
        ok = c.post("/api/capture/save", headers=h, json={
            "title": "Estágio em Desenvolvimento Backend TESTE", "company": "Empresa Fictícia TESTE",
            "location": "Barueri, SP", "url": "https://www.linkedin.com/jobs/view/9990002/"})
        assert ok.status_code == 200 and ok.json()["saved"]["opportunity_id"]
        assert intel_repo.get_opportunity(db, ok.json()["saved"]["opportunity_id"])
        assert c.post("/api/capture/stop", headers=h).json()["active"] is False
        assert "Desenvolver APIs" not in caplog.text and "Empresa Fictícia" not in caplog.text
    finally:
        eng.shutdown(timeout=5)


# Ctrl+A na página de BUSCA do LinkedIn: lista de vagas à esquerda (vem antes no texto) e a vaga aberta à direita.
LINKEDIN_SEARCH_LIKE = """Pular para conteúdo principal
Início
Vagas
Estágio Python em São Paulo, SP
125 resultados
Desenvolvedor Python Júnior TESTE A
Empresa Lista Um TESTE
São Paulo, SP (Híbrido)
Promovida
Analista de Dados Júnior TESTE B
Empresa Lista Dois TESTE
Osasco, SP (Presencial)
Estágio em Automação RPA TESTE
Empresa Lista Três TESTE
Barueri, SP (Remoto)
Estágio em Automação RPA TESTE
Empresa Lista Três TESTE
Barueri, SP · há 3 dias · 40 candidaturas
Remoto · Estágio
Competências: Python, Engenharia de software e mais 2
Candidatura simplificada
Salvar
Sobre a vaga
Estágio para automatizar processos com Python e UiPath.
Responsabilidades:
- Criar robôs de automação
Requisitos:
- Cursando Sistemas de Informação
- Python
Sobre a empresa
Empresa fictícia.
"""


def test_search_page_copy_picks_the_open_job_not_the_list():
    d = extract(LINKEDIN_SEARCH_LIKE)
    assert d.title == "Estágio em Automação RPA TESTE"
    assert d.company == "Empresa Lista Três TESTE"
    assert d.location.startswith("Barueri, SP")
    assert "Desenvolvedor Python Júnior TESTE A" not in d.description  # a lista da esquerda fica de fora
    assert "Criar robôs de automação" in d.description


def test_ignored_job_is_remembered_and_flagged_when_copied_again(setup):
    cap, clip, db, _ = setup
    cap.start()
    clip.copy(GUPY_LIKE)
    cap.poll_once()
    assert cap.state()["preview"]["ignored"] is None
    cap.ignore()
    assert _count(db) == 0  # ignorar não cria vaga
    clip.copy(GUPY_LIKE + "\n")  # a mesma vaga copiada de novo (outra busca, outro dia)
    cap.poll_once()
    assert cap.state()["preview"]["ignored"].startswith("Você já ignorou esta vaga em ")
    clip.copy(LINKEDIN_LIKE)  # outra vaga: sem aviso
    cap.poll_once()
    assert cap.state()["preview"]["ignored"] is None


def test_capture_tells_which_resume_to_send(setup, config):
    cap, clip, db, eng = setup
    cap.start()
    clip.copy(LINKEDIN_LIKE)
    cap.poll_once()
    assert cap.state()["preview"]["resume"] is None  # nenhum currículo com arquivo
    for name, focus in (("Backend TESTE", ["backend"]), ("QA TESTE", ["qa"])):
        r = config.create_resume(ResumeIn(name=name, data=ResumeData(focus=focus)))
        config.attach_resume_file(r.id, f"{name}.pdf", b"%PDF-1.4 TESTE")
    clip.copy(LINKEDIN_LIKE + "\n")
    cap.poll_once()
    assert cap.state()["preview"]["resume"]["file_name"] == "Backend TESTE.pdf"
    clip.copy(GUPY_LIKE)
    cap.poll_once()
    assert cap.state()["preview"]["resume"]["file_name"] == "QA TESTE.pdf"
    # depois de salvar, a ficha e o histórico mostram a mesma indicação
    saved = cap.save("Estágio em QA TESTE", "Empresa TESTE", "São Paulo, SP", "https://exemplo.invalid/vaga/1")["saved"]
    detail = eng.intel.detail(saved["opportunity_id"], {})
    assert detail["resume"]["file_name"] == "QA TESTE.pdf"
