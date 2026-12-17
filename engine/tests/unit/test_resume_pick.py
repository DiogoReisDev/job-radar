"""Arquivo de cada currículo e indicação de qual enviar. Currículos e vagas FICTÍCIOS (TESTE)."""

from __future__ import annotations

import pytest

from job_radar.intel import resume_pick
from job_radar.intel.classify import classify
from job_radar.intel.normalize import normalize
from job_radar.intel.service import IntelService
from job_radar.settings.models import Project, ResumeData, ResumeIn, Technology
from job_radar.settings.resume_files import ResumeFileError, safe_name
from job_radar.settings.resume_import import parse_resume

PDF = b"%PDF-1.4 TESTE"


def add(config, name, focus, *, techs=(), shown=(), lang="pt", file=True):
    data = ResumeData(focus=focus, doc_language=lang, technologies=[Technology(name=t) for t in techs],
                      projects=[Project(name="Projeto TESTE", technologies=list(shown))])
    r = config.create_resume(ResumeIn(name=name, data=data))
    return config.attach_resume_file(r.id, f"{name}.pdf", PDF) if file else r


@pytest.fixture
def three(config):
    add(config, "Dev TESTE", ["software_geral", "backend", "fullstack"], techs=["Python", "SQL", "React"])
    add(config, "Dados TESTE", ["rpa_automacao", "dados"], techs=["Python", "SQL"])
    add(config, "QA TESTE", ["qa"], techs=["Python", "SQL"])
    return config


def choose(config, title, description):
    n = normalize(title=title, company="Empresa TESTE", location="Barueri, SP", description=description, url="")
    req = IntelService._columns(n)["requirements"]
    act = classify(title, req["responsibilities"], req["requirements"], req["differentials"], req["other"],
                   req["structured"])
    return resume_pick.pick(req, {"main": act.main, "distribution": act.distribution},
                            resume_pick.candidates(config.list_resumes()))


@pytest.mark.parametrize(("title", "work", "expected"), [
    ("Estágio Backend TESTE", "Desenvolver APIs em Python com FastAPI", "Dev TESTE"),
    ("Desenvolvedor Full Stack Júnior TESTE", "Criar telas em React e APIs em Node.js", "Dev TESTE"),
    ("Estágio RPA TESTE", "Criar robôs no UiPath e automações de processos", "Dados TESTE"),
    ("Estágio em Dados TESTE", "Apoiar relatórios e planilhas", "Dados TESTE"),
    ("Estágio em QA TESTE", "Escrever casos de teste e automatizar testes", "QA TESTE"),
])
def test_each_job_gets_the_matching_resume(three, title, work, expected):
    out = choose(three, title, f"Responsabilidades:\n- {work}\nRequisitos:\n- Python, SQL")
    assert out["name"] == expected
    assert out["file_name"] == f"{expected}.pdf"
    assert out["reasons"]


def test_tie_goes_to_primary_and_says_so(three):
    out = choose(three, "Analista de Suporte TESTE", "Responsabilidades:\n- Suporte ao usuário, chamados e hardware")
    assert out["name"] == "Dev TESTE" and out["tie"]
    assert any("Serve quase igual" in r for r in out["reasons"])


def test_english_ad_prefers_english_resume(three):
    add(three, "Dev EN TESTE", ["software_geral"], techs=["Python"], lang="en")
    text = ("About the role: you will join the team and work with the product team to build the services that our "
            "customers use for the day to day of the company.\nResponsibilities:\n- Build APIs with Python for our "
            "platform and work with the team on new features\nRequirements:\n- You are a student and you know Python")
    out = choose(three, "Software Engineer Intern TESTE", text)
    assert out["name"] == "Dev EN TESTE"
    assert choose(three, "Estágio Backend TESTE", "Responsabilidades:\n- APIs em Python")["name"] == "Dev TESTE"


def test_only_resumes_with_file_are_candidates(config):
    r = add(config, "Sem arquivo TESTE", ["qa"], file=False)
    assert choose(config, "Estágio em QA TESTE", "Responsabilidades:\n- Casos de teste") is None
    r = config.attach_resume_file(r.id, "cv.pdf", PDF)
    assert choose(config, "Estágio em QA TESTE", "Responsabilidades:\n- Casos de teste")["resume_id"] == r.id
    (config.files.dir / "cv.pdf").unlink()  # apagado por fora do app
    assert config.get_resume(r.id).file.missing
    assert choose(config, "Estágio em QA TESTE", "Responsabilidades:\n- Casos de teste") is None


def test_used_technology_counts_more_than_listed(config):
    add(config, "Lista TESTE", ["backend"], techs=["Python", "PostgreSQL"])
    add(config, "Usa TESTE", ["backend"], techs=["Python", "PostgreSQL"], shown=["Python", "PostgreSQL"])
    out = choose(config, "Estágio Backend TESTE", "Responsabilidades:\n- APIs\nRequisitos:\n- Python, PostgreSQL")
    assert out["name"] == "Usa TESTE" and not out["tie"]


# ------------------------------------------------------------------ arquivos

def test_file_replace_rename_and_delete(config):
    r = add(config, "CV TESTE", ["qa"])
    d = config.files.dir
    r = config.attach_resume_file(r.id, "Novo nome.docx", b"PK\x03\x04 TESTE")
    assert r.file.name == "Novo nome.docx" and [p.name for p in d.iterdir()] == ["Novo nome.docx"]
    r = config.rename_resume_file(r.id, "Fulano_TESTE_QA")
    assert r.file.name == "Fulano_TESTE_QA.docx" and r.file.size > 0
    other = config.create_resume(ResumeIn(name="Outro TESTE"))
    other = config.attach_resume_file(other.id, "fulano_teste_qa.docx", b"PK\x03\x04 OUTRO")
    assert other.file.name == "fulano_teste_qa (2).docx"  # não sobrescreve o arquivo de outro currículo
    config.delete_resume(r.id)
    assert [p.name for p in d.iterdir()] == ["fulano_teste_qa (2).docx"]
    assert config.remove_resume_file(other.id).file is None and not list(d.iterdir())


def test_file_survives_resume_edit(config):
    r = add(config, "CV TESTE", ["qa"])
    r = config.update_resume(r.id, ResumeIn(name="CV TESTE 2", data=r.data))
    assert r.file and r.file.name == "CV TESTE.pdf"


@pytest.mark.parametrize("name", ["..\\..\\fora.pdf", "../../fora.pdf", "C:\\Windows\\fora.pdf"])
def test_file_name_never_leaves_the_folder(config, name):
    r = config.create_resume(ResumeIn(name="CV TESTE"))
    r = config.attach_resume_file(r.id, name, PDF)
    assert r.file.name == "fora.pdf"
    assert [p.name for p in config.files.dir.iterdir()] == ["fora.pdf"]


@pytest.mark.parametrize(("name", "content"), [
    ("virus.exe", b"MZ"), ("cv.pdf", b"MZ nao e pdf"), ("cv.pdf", b""), ("CON.pdf", PDF), ("   .pdf", PDF),
])
def test_bad_files_are_refused(config, name, content):
    r = config.create_resume(ResumeIn(name="CV TESTE"))
    with pytest.raises(ResumeFileError):
        config.attach_resume_file(r.id, name, content)
    assert config.get_resume(r.id).file is None


def test_safe_name_strips_what_windows_refuses():
    assert safe_name('CV: "QA" <2026>?.pdf', ".pdf") == "CV QA 2026.pdf"


# ------------------------------------------------------------------ importação (defeitos vistos em 12/12/2026)

RESUME_PDF_LIKE = """Fulano de Tal TESTE 1
FULANO DE TAL TESTE
Estágio em QA e Testes de Software | Python e APIs
Cidade TESTE, SP | fulano@exemplo.invalid
EXPERIÊNCIA PROFISSIONAL
Empresa Fictícia — Estagiário de Automação / RPA
Junho de 2023 – Dezembro de 2023
• Manutenção de robôs em Python.
PROJETOS EM DESTAQUE
Projeto Um — sistema TESTE
Junho–Agosto de 2026 • Em produção
• Agenda e financeiro.
Tecnologias: TypeScript, React, Google
Calendar API.
Projeto Dois — app TESTE
Outubro de 2026 • não publicado
• API assíncrona.
Tecnologias: Python, FastAPI.
Fulano de Tal TESTE 2
FULANO DE TAL TESTE
PROJETOS, COMPETÊNCIAS E FORMAÇÃO
PROJETOS EM DESTAQUE — CONTINUAÇÃO
Projeto Três (código aberto) dez/2026
Coleta de dados TESTE.
FORMAÇÃO ACADÊMICA
FIAP — Análise e Desenvolvimento de Sistemas
Início previsto: janeiro de 2027
Universidade Fictícia — Engenharia de Software
Ingresso em 2022 • curso não concluído
CURSOS E IDIOMAS
Escola TESTE — Segurança • em andamento; Linux, redes, Python, reconhecimento e
segurança de aplicações web.
Português: nativo • Inglês: intermediário
Disponibilidade: presencial, híbrido ou remoto.
"""


def test_import_reads_pdf_without_blank_lines():
    d = parse_resume(RESUME_PDF_LIKE, "Fulano_QA").data
    assert (d.experiences[0].company, d.experiences[0].role) == ("Empresa Fictícia", "Estagiário de Automação / RPA")
    assert [p.name for p in d.projects] == ["Projeto Um — sistema TESTE", "Projeto Dois — app TESTE",
                                            "Projeto Três (código aberto)"]
    assert [(e.institution, e.status) for e in d.education] == [("FIAP", "a_iniciar"),
                                                                 ("Universidade Fictícia", "nao_concluido")]
    assert d.certifications == ["Escola TESTE — Segurança • em andamento",
                                "Linux, redes, Python, reconhecimento e segurança de aplicações web"]
    assert {(x.name, x.level) for x in d.languages} == {("Português", "nativo"), ("Inglês", "intermediario")}
    assert d.focus == ["qa"] and d.doc_language == "pt"


def test_import_inline_courses_and_role_comma_company():
    d = parse_resume("Fulano TESTE\nFormação\nAnálise e Desenvolvimento de Sistemas (Tecnólogo), FIAP\n"
                     "Cursos, Escola TESTE (2026): Python (28 h), SQL Server (5 h) e Banco de Dados (5 h)\n"
                     "Experiência\nEstagiário de Automação / RPA, Empresa Fictícia jun/2023 – dez/2023\n- Robôs").data
    assert d.certifications == ["Python (28 h)", "SQL Server (5 h)", "Banco de Dados (5 h)"]
    assert d.experiences[0].company == "Empresa Fictícia"
    assert (d.education[0].course, d.education[0].institution) == (
        "Análise e Desenvolvimento de Sistemas (Tecnólogo)", "FIAP")
