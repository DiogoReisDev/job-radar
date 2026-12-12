"""Importar currículo de arquivo — dados FICTÍCIOS (TESTE); arquivos gerados no próprio teste."""

import io
import zipfile

import pytest

from job_radar.settings.resume_import import (
    ResumeImportError,
    extract_text,
    find_range,
    import_file,
    parse_resume,
)

CV = """FULANO TESTE
Desenvolvedor Backend Júnior | São Paulo - SP
fulano.teste@example.invalid | github.com/fulano-teste

RESUMO
Estudante buscando estágio em backend com Python (TESTE).

EXPERIÊNCIA PROFISSIONAL
Estagiário de Suporte - Empresa Teste Ltda
Mar/2024 - Atual
- Automação de rotinas com Python e Excel
- Atendimento a chamados internos

Auxiliar Administrativo | Loja Fictícia
01/2022 - 12/2023
- Controle de planilhas

FORMAÇÃO ACADÊMICA
Tecnólogo em Análise e Desenvolvimento de Sistemas
Faculdade Teste de Tecnologia
2024 - 2026 (cursando)

Técnico em Informática - Etec Teste
2019 - 2021

HABILIDADES
Python (intermediário), Django, SQL, Git, Docker (básico)
Comunicação; Trabalho em equipe

PROJETOS
API de Tarefas TESTE - github.com/fulano-teste/api-tarefas
API REST em FastAPI com PostgreSQL.

IDIOMAS
Inglês - intermediário
Espanhol: básico

CURSOS E CERTIFICAÇÕES
Python para Iniciantes - Curso Teste (40h)
"""


def test_parse_sections_from_text():
    r = parse_resume(CV)
    d = r.data
    assert "estágio em backend" in d.summary
    assert [(e.role, e.company, e.start, e.end) for e in d.experiences] == [
        ("Estagiário de Suporte", "Empresa Teste Ltda", "2024-03", ""),
        ("Auxiliar Administrativo", "Loja Fictícia", "2022-01", "2023-12"),
    ]
    assert "Estagiário de Suporte" not in d.experiences[0].description  # cabeçalho não vira descrição
    assert "Automação de rotinas" in d.experiences[0].description
    edu = {e.degree: e for e in d.education}
    assert edu["tecnologo"].institution == "Faculdade Teste de Tecnologia"
    assert edu["tecnologo"].status == "cursando" and edu["tecnologo"].end_expected == "2026"
    assert edu["tecnico"].institution == "Etec Teste" and edu["tecnico"].status == "concluido"
    assert d.projects[0].name == "API de Tarefas TESTE"
    assert d.projects[0].url == "https://github.com/fulano-teste/api-tarefas"
    assert {(lang.name, lang.level) for lang in d.languages} == {("Inglês", "intermediario"), ("Espanhol", "basico")}
    assert d.skills == ["Comunicação", "Trabalho em equipe"]
    assert d.certifications == ["Python para Iniciantes - Curso Teste (40h)"]


def test_technologies_only_what_is_written_and_level_per_item():
    techs = {t.name: t.level for t in parse_resume(CV).data.technologies}
    assert techs["Python"] == "intermediario"  # nível escrito no item dele
    assert techs["Docker"] == "basico" and techs["Django"] == "basico"
    assert "GitHub" not in techs  # só aparece como link: link não é competência
    assert "Java" not in techs and "React" not in techs  # nada presumido


def test_warns_when_levels_are_missing():
    r = parse_resume("HABILIDADES\nPython, SQL, Git e mais texto TESTE para passar do mínimo")
    assert any("Básico" in w for w in r.warnings)


def test_warns_when_no_sections_recognized():
    r = parse_resume("Texto solto de currículo TESTE com Python e Inglês avançado, sem títulos.")
    assert any("títulos das seções" in w for w in r.warnings)
    assert [t.name for t in r.data.technologies] == ["Python"]
    assert r.data.languages[0].level == "avancado"


@pytest.mark.parametrize(("text", "expected"), [
    ("Jan/2023 - Dez/2024", ("2023-01", "2024-12", False)),
    ("03/2021 a 05/2022", ("2021-03", "2022-05", False)),
    ("janeiro de 2024 – atual", ("2024-01", "", True)),
    ("2019 - 2021", ("2019", "2021", False)),
])
def test_date_ranges(text, expected):
    assert find_range(text) == expected


def _docx(paragraphs: list[str]) -> bytes:
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def _odt(paragraphs: list[str]) -> bytes:
    t = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    body = "".join(f"<text:p>{p}</text:p>" for p in paragraphs)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><office:document-content xmlns:text="{t}" ' \
          f'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"><office:body>{body}' \
          "</office:body></office:document-content>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("content.xml", xml)
    return buf.getvalue()


def _pdf(lines: list[str]) -> bytes:
    """PDF mínimo de 1 página com texto (Helvetica), xref com offsets corretos."""
    ops = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(ops)} >>\nstream\n{ops}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


LINES = ["HABILIDADES", "Python (avancado), SQL, Git", "IDIOMAS", "Ingles - fluente"]


@pytest.mark.parametrize(("name", "builder"), [("cv.docx", _docx), ("cv.odt", _odt), ("cv.pdf", _pdf)])
def test_reads_common_formats(name, builder):
    r = import_file(name, builder(LINES))
    techs = {t.name: t.level for t in r.data.technologies}
    assert techs == {"Python": "avancado", "SQL": "basico", "Git": "basico"}
    assert [(lang.name, lang.level) for lang in r.data.languages] == [("Inglês", "fluente")]


def test_txt_in_windows_encoding():
    content = "HABILIDADES\nPython, SQL — currículo TESTE com acentuação: ação".encode("cp1252")
    assert "ação" in extract_text("cv.txt", content)


@pytest.mark.parametrize(("name", "content", "msg"), [
    ("cv.doc", b"x" * 100, "Word antigo"),
    ("cv.xlsx", b"x" * 100, "não suportado"),
    ("cv.txt", b"", "vazio"),
    ("cv.pdf", b"isto nao e pdf" * 10, "PDF"),
    ("cv.docx", b"nao e zip" * 10, "documento"),
    ("cv.pdf", _pdf([]), "escaneado"),  # PDF sem texto
])
def test_clear_errors(name, content, msg):
    with pytest.raises(ResumeImportError, match=msg):
        import_file(name, content)


def test_size_limit():
    with pytest.raises(ResumeImportError, match="5 MB"):
        extract_text("cv.txt", b"a" * (5 * 1024 * 1024 + 1))


def test_generic_graduacao_is_not_assumed_bachelor():
    text = "FORMAÇÃO\nGraduação em Sistemas de Informação\nUniversidade Teste\n2025 - 2028 (cursando)\n"
    [edu] = parse_resume(text).data.education
    assert edu.degree == "graduacao" and edu.institution == "Universidade Teste" and edu.status == "cursando"
