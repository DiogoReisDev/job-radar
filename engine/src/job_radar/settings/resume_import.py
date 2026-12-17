"""Importar currículo de arquivo (PDF, DOCX, ODT, TXT) — só regras locais, sem IA e sem rede.

1. Extrai o texto do arquivo (pypdf para PDF; zip + XML da biblioteca padrão para DOCX/ODT).
2. Divide em seções pelos títulos usuais ("Experiência", "Formação", "Idiomas"...).
3. Preenche um `ResumeData` com o que está ESCRITO no arquivo: tecnologias só se aparecem no texto
   (catálogo do app), nível só se escrito ao lado (senão "básico"). Nada é presumido.

O conteúdo do arquivo nunca vai para o log; erros têm mensagens genéricas.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from job_radar.intel.keywords import fold
from job_radar.intel.normalize import find_techs, is_mostly_english
from job_radar.intel.resume_pick import title_focus
from job_radar.settings.models import Education, Experience, Language, Project, ResumeData, Technology

MAX_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 20
MAX_XML_BYTES = 20 * 1024 * 1024  # proteção contra arquivo compactado gigante
SUPPORTED = (".pdf", ".docx", ".odt", ".txt", ".md")


class ResumeImportError(ValueError):
    """Arquivo que não dá para ler — mensagem pronta para a tela."""


@dataclass
class ImportResult:
    data: ResumeData
    warnings: list[str] = field(default_factory=list)
    found: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------- texto do arquivo

def extract_text(filename: str, content: bytes) -> str:
    name = filename.lower().strip()
    if len(content) > MAX_BYTES:
        raise ResumeImportError("Arquivo maior que 5 MB.")
    if not content:
        raise ResumeImportError("Arquivo vazio.")
    if name.endswith(".pdf"):
        text = _pdf_text(content)
    elif name.endswith(".docx"):
        text = _zip_xml_text(content, "word/document.xml", _docx_paragraphs)
    elif name.endswith(".odt"):
        text = _zip_xml_text(content, "content.xml", _odt_paragraphs)
    elif name.endswith((".txt", ".md")):
        text = _decode(content)
    elif name.endswith(".doc"):
        raise ResumeImportError("Arquivo .doc (Word antigo) não é suportado: no Word, salve como PDF ou .docx.")
    else:
        raise ResumeImportError("Formato não suportado. Use PDF, Word (.docx), OpenDocument (.odt) ou texto (.txt).")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    if len(re.sub(r"\s", "", text)) < 30:
        raise ResumeImportError("Não achei texto no arquivo. Se for um PDF escaneado (imagem), "
                           "exporte o currículo do Word/Docs como PDF ou cadastre à mão.")
    return text


def _decode(content: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1")


def _pdf_text(content: bytes) -> str:
    from pypdf import PdfReader  # import local: só carrega quando importa um PDF
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise ResumeImportError("PDF protegido por senha: gere uma cópia sem senha.")
        pages = reader.pages[:MAX_PDF_PAGES]
        return "\n".join((p.extract_text() or "") for p in pages)
    except ResumeImportError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError) as exc:
        raise ResumeImportError("Não consegui ler este PDF (arquivo corrompido ou fora do padrão).") from exc


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT_NS = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"


def _zip_xml_text(content: bytes, member: str, paragraphs) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            info = z.getinfo(member)
            if info.file_size > MAX_XML_BYTES:
                raise ResumeImportError("Documento grande demais.")
            root = ET.fromstring(z.read(member))
    except ResumeImportError:
        raise
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        raise ResumeImportError("Não consegui ler este documento (arquivo corrompido ou fora do padrão).") from exc
    return "\n".join(paragraphs(root))


def _docx_paragraphs(root: ET.Element):
    for p in root.iter(W + "p"):
        parts = []
        for el in p.iter():
            if el.tag == W + "t" and el.text:
                parts.append(el.text)
            elif el.tag == W + "tab":
                parts.append(" ")
            elif el.tag in (W + "br", W + "cr"):
                parts.append("\n")
        yield "".join(parts)


def _odt_paragraphs(root: ET.Element):
    for el in root.iter():
        if el.tag in (TEXT_NS + "p", TEXT_NS + "h"):
            yield "".join(el.itertext())


# ---------------------------------------------------------------- seções

SECTIONS: list[tuple[str, tuple[str, ...]]] = [
    ("summary", ("resumo", "resumo profissional", "sobre mim", "sobre", "perfil", "perfil profissional", "objetivo",
                 "objetivo profissional", "apresentacao", "summary", "about me", "profile", "objective")),
    ("experiences", ("experiencia", "experiencias", "experiencia profissional", "experiencias profissionais",
                     "historico profissional", "atuacao profissional", "experience", "work experience",
                     "professional experience", "employment history")),
    ("education", ("formacao", "formacao academica", "educacao", "escolaridade", "formacao escolar",
                   "education", "academic background")),
    ("projects", ("projetos", "projetos pessoais", "projetos academicos", "portfolio", "projects", "key projects",
                  "selected projects", "personal projects")),
    ("skills", ("habilidades", "competencias", "conhecimentos", "conhecimentos tecnicos", "habilidades tecnicas",
                "tecnologias", "hard skills", "soft skills", "skills", "stack", "ferramentas", "technical skills",
                "competencias tecnicas", "qualificacoes")),
    ("languages", ("idiomas", "linguas", "languages")),
    ("certifications", ("certificacoes", "certificados", "cursos", "cursos complementares", "cursos e certificacoes",
                        "certificacoes e cursos", "formacao complementar", "certifications", "courses")),
    ("other", ("informacoes adicionais", "atividades", "voluntariado", "premios", "referencias", "contato",
               "dados pessoais", "interesses")),
]
_HEADER = {alias: key for key, aliases in SECTIONS for alias in aliases}


def _header_key(line: str) -> str | None:
    f = fold(line).strip(" :-–—•*#|").replace("&", "e")
    f = re.sub(r"\s+", " ", f)
    if not f or len(f) > 40:
        return None
    if f in _HEADER:
        return _HEADER[f]
    # "Experiência Profissional e Projetos" → primeira seção citada no começo
    for alias, key in _HEADER.items():
        if f.startswith(alias + " ") and len(f) <= len(alias) + 26:
            return key
    # Título de página em maiúsculas: "PROJETOS, COMPETÊNCIAS E FORMAÇÃO"
    if line.isupper() and "," in f:
        return _HEADER.get(f.split(",")[0].strip())
    return None


_INLINE_COURSES = re.compile(r"^(cursos|certificacoes|certificados|courses|certifications)\b[^:]{0,40}:\s*\S")


def _page_noise(lines: list[str]) -> re.Pattern | None:
    """Nome da pessoa repetido no topo das páginas do PDF ("Fulano de Tal 2")."""
    first = next((fold(x) for x in lines if x.strip()), "")
    name = re.sub(r"\s*\d+$", "", first)
    return re.compile(re.escape(name) + r"\s*\d*$") if 3 < len(name) <= 60 and " " in name else None


def split_sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"header": []}
    cur = "header"
    lines = text.split("\n")
    noise = _page_noise(lines)
    for raw in lines:
        line = raw.strip()
        if cur != "header" and line and noise and noise.match(fold(line)):
            continue
        if _INLINE_COURSES.match(fold(line)):  # "Cursos, Escola (2026): A, B e C" dentro de outra seção
            out.setdefault("certifications", []).append(line.split(":", 1)[1].strip())
            continue
        key = _header_key(line) if line else None
        if key:
            cur = key
            out.setdefault(cur, [])
            continue
        out.setdefault(cur, []).append(line)
    return out


def _blocks(lines: list[str]) -> list[list[str]]:
    """Agrupa linhas em blocos separados por linha vazia."""
    blocks, cur = [], []
    for line in lines:
        if line:
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


_BULLET = re.compile(r"^[\-–—•●▪◦*·>]+\s*")


def _clean(line: str) -> str:
    return _BULLET.sub("", line).strip()


# ---------------------------------------------------------------- datas

MONTHS = {"jan": 1, "fev": 2, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7,
          "ago": 8, "aug": 8, "set": 9, "sep": 9, "out": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12}
_MONTH_WORD = r"(jan|fev|feb|mar|abr|apr|mai|may|jun|jul|ago|aug|set|sep|out|oct|nov|dez|dec)[a-zç]*\.?"
_DATE = (r"(?:" + _MONTH_WORD + r"\s*(?:de\s*)?[/\-. ]?\s*(\d{4})|(\d{1,2})\s*[/\-.]\s*(\d{4})|(\d{4}))")
_NOW = r"(atual|atualmente|presente|o momento|hoje|em andamento|cursando|current|present|now)"
_RANGE = re.compile(_DATE + r"\s*(?:-|–|—|a|ate|até|to|\|)\s*(?:" + _DATE + r"|" + _NOW + r")", re.I)
_SINGLE = re.compile(_DATE, re.I)


def _ym(groups: tuple) -> str:
    mword, y1, mnum, y2, yonly = groups
    if mword and y1:
        return f"{y1}-{MONTHS[mword[:3].lower()]:02d}"
    if mnum and y2 and 1 <= int(mnum) <= 12:
        return f"{y2}-{int(mnum):02d}"
    if yonly:
        return yonly
    return ""


def find_range(text: str) -> tuple[str, str, bool] | None:
    """(início, fim, atual?) da primeira faixa de datas do texto; fim vazio = atual."""
    m = _RANGE.search(fold(text))
    if not m:
        return None
    g = m.groups()
    start, end_groups, now = _ym(g[0:5]), g[5:10], g[10]
    if now:
        return start, "", True
    return start, _ym(end_groups), False


# ---------------------------------------------------------------- partes do currículo

_URL = re.compile(r"(https?://\S+|(?:www\.)?(?:github|gitlab|linkedin)\.com/\S+)", re.I)

_LEVEL_WORDS = [("avancado", "avancado"), ("advanced", "avancado"), ("intermediario", "intermediario"),
                ("intermediate", "intermediario"), ("basico", "basico"), ("basic", "basico"),
                ("iniciante", "basico"), ("beginner", "basico")]


_EMAIL = re.compile(r"\S+@\S+")


def _no_links(text: str) -> str:
    """Links e e-mails não são competência escrita (github.com não quer dizer "sabe GitHub")."""
    return _EMAIL.sub(" ", _URL.sub(" ", text))


def technologies(text: str) -> list[Technology]:
    """Só tecnologias escritas no texto; nível só se estiver no MESMO item ("Python (intermediário)")."""
    text = _no_links(text)
    found = find_techs(text)
    items = [fold(it) for line in text.split("\n") for it in re.split(r"[,;|•]", line)]
    out = []
    for name in found:
        level = "basico"
        pat = re.compile(r"(?<![a-z0-9])" + re.escape(fold(name)) + r"(?![a-z0-9])")
        for it in items:
            if pat.search(it):
                levels = {lv for w, lv in _LEVEL_WORDS if w in it}
                if len(levels) == 1:
                    level = levels.pop()
                    break
        out.append(Technology(name=name, level=level))
    return out


LANGS = {"ingles": "Inglês", "english": "Inglês", "espanhol": "Espanhol", "spanish": "Espanhol",
         "frances": "Francês", "french": "Francês", "alemao": "Alemão", "german": "Alemão",
         "italiano": "Italiano", "italian": "Italiano", "japones": "Japonês", "mandarim": "Mandarim",
         "portugues": "Português", "portuguese": "Português"}
LANG_LEVELS = [("nativo", "nativo"), ("native", "nativo"), ("materno", "nativo"), ("fluente", "fluente"),
               ("fluent", "fluente"), ("avancado", "avancado"), ("advanced", "avancado"),
               ("intermediario", "intermediario"), ("intermediate", "intermediario"), ("tecnico", "intermediario"),
               ("basico", "basico"), ("basic", "basico"), ("iniciante", "basico"), ("beginner", "basico")]


def languages(lines: list[str], whole_text: str) -> list[Language]:
    source = lines if any(line for line in lines) else whole_text.split("\n")
    out: dict[str, Language] = {}
    for line in source:
        f = fold(line)
        for word, name in LANGS.items():
            if re.search(r"(?<![a-z])" + word + r"(?![a-z])", f) and name not in out:
                # nível: palavra mais próxima depois do idioma; em inglês ele costuma vir antes ("Native Portuguese")
                piece = next((x for x in re.split(r"[|;•]", f) if word in x), f)
                tail = piece[piece.index(word):]
                hits = [(tail.find(w), lv) for w, lv in LANG_LEVELS if w in tail]
                hits = hits or [(-piece.rfind(w), lv) for w, lv in LANG_LEVELS if w in piece]
                level = min(hits)[1] if hits else None  # nível escrito mais perto, depois do idioma
                if name == "Português" and not level:
                    level = "nativo"
                if level or lines:  # na seção de idiomas, idioma sem nível entra como básico
                    out[name] = Language(name=name, level=level or "basico")
    return list(out.values())


_DEGREES = [("tecnologo", "tecnologo"), ("tecnologia em", "tecnologo"), ("technology degree", "tecnologo"),
            ("bachelor", "bacharelado"), ("software engineering", "bacharelado"), ("bacharelado", "bacharelado"),
            ("bacharel", "bacharelado"), ("licenciatura", "licenciatura"), ("pos-graduacao", "pos"),
            ("pos graduacao", "pos"), ("mba", "pos"), ("especializacao", "pos"), ("mestrado", "pos"),
            ("tecnico", "tecnico"), ("ensino medio", "outro"), ("graduacao", "graduacao"),
            ("engenharia", "bacharelado"), ("ciencia da computacao", "bacharelado"),
            ("sistemas de informacao", "bacharelado")]
_INSTITUTION = re.compile(r"(universidade|faculdade|fatec|etec|senai|senac|instituto|centro universitario|"
                          r"escola|colegio|college|university|usp|unicamp|unesp|ufabc|mackenzie|unip|uninove|"
                          r"fiap|anhanguera|estacio|cruzeiro do sul|unifesp|puc|ifsp|impacta|sp tech)", re.I)
_STATUS = [("trancad", "trancado"), ("nao conclu", "nao_concluido"), ("not completed", "nao_concluido"),
           ("expected graduation", "cursando"), ("inicio previsto", "a_iniciar"), ("expected start", "a_iniciar"),
           ("incomplet", "nao_concluido"),
           ("a iniciar", "a_iniciar"), ("inicio em", "a_iniciar"), ("ingresso em", "a_iniciar"),
           ("cursando", "cursando"), ("em andamento", "cursando"), ("previsao", "cursando"),
           ("conclusao prevista", "cursando"), ("conclu", "concluido"), ("completo", "concluido"),
           ("formado", "concluido")]


def education(lines: list[str]) -> list[Education]:
    entries: list[list[str]] = []
    for block in _blocks(lines):
        cur: list[str] = []
        for line in block:
            starts_new = any(d in fold(line) for d, _ in _DEGREES) and any(
                any(d in fold(x) for d, _ in _DEGREES) for x in cur)
            # outra instituição = outra formação (mesmo quando a anterior não diz o grau)
            starts_new = starts_new or (bool(_INSTITUTION.search(fold(line)))
                                        and any(_INSTITUTION.search(fold(x)) for x in cur))
            if starts_new:
                entries.append(cur)
                cur = []
            cur.append(_clean(line))
        if cur:
            entries.append(cur)
    out = []
    for e in entries:
        joined = fold(" ".join(e))
        degree = next((dg for d, dg in _DEGREES if d in joined), None)
        inst_line = next((x for x in e if _INSTITUTION.search(fold(x))), "")
        if not degree and not inst_line:
            continue
        course_line = next((x for x in e if any(d in fold(x) for d, _ in _DEGREES) and x != inst_line), "")
        # "Curso - Instituição" na mesma linha
        if not course_line and inst_line and _PARTS.search(inst_line):
            parts = _PARTS.split(inst_line)
            course_line = next((p for p in parts if not _INSTITUTION.search(fold(p))), "")
        status = next((st for k, st in _STATUS if k in joined), None)
        rng = find_range(" ".join(e))
        start, end = (rng[0], rng[1]) if rng else ("", "")
        if not rng:
            single = _SINGLE.findall(fold(" ".join(e)))
            years = [_ym(s) for s in single if _ym(s)]
            if years:
                end = years[-1]
        if not status:
            status = "cursando" if (rng and rng[2]) else ("concluido" if end else "cursando")
        out.append(Education(institution=_strip_dates(_inst_name(inst_line)), course=_strip_dates(course_line),
                             degree=degree or "outro", status=status, start=start, end_expected=end))
    return out


_PARTS = re.compile(r"\s[-–—|]\s|,\s")


def _inst_name(line: str) -> str:
    if _PARTS.search(line):
        parts = _PARTS.split(line)
        return next((p for p in parts if _INSTITUTION.search(fold(p))), line)
    return line


def _strip_dates(s: str) -> str:
    s = _RANGE.sub("", s) if _RANGE.search(s) else s
    s = re.sub(r"\(\s*\)|\s[-–—|]\s*$", "", s)
    s = re.sub(r"\s*(previs[aã]o de conclus[aã]o|conclus[aã]o prevista|expected graduation|in[ií]cio previsto|"
               r"a partir de|ingresso em|started in)\b.*$", "", s, flags=re.I)
    s = s.strip(" -–—|,")
    return s if s.count("(") == s.count(")") else s.strip("()").strip()


_ROLE = re.compile(r"\b(estagi|analista|desenvolvedor|developer|engenheir|engineer|intern\b|assistente|auxiliar|"
                   r"tecnic[oa]\b|programador|consultor|gerente|coordenador|supervisor|tester|aprendiz|trainee|"
                   r"manager|assistant)")


def _is_role(text: str) -> bool:
    return bool(_ROLE.search(fold(text)))


def experiences(lines: list[str]) -> list[Experience]:
    # Um bloco novo começa em linha vazia OU numa linha com faixa de datas que vem depois de descrição.
    blocks: list[list[str]] = []
    for block in _blocks(lines):
        cur: list[str] = []
        for line in block:
            if cur and find_range(line) and any(find_range(x) for x in cur):
                # data nova: o cabeçalho da nova experiência pode ser a linha anterior (cargo)
                head = cur.pop() if len(cur) > 1 and not _BULLET.match(cur[-1]) else None
                blocks.append(cur)
                cur = [head] if head else []
            cur.append(line)
        if cur:
            blocks.append(cur)
    out = []
    for b in blocks:
        text = "\n".join(b)
        rng = find_range(text)
        head_lines = [x for x in b[:3] if not _BULLET.match(x)]
        heads = [h for h in (_strip_dates(x) for x in head_lines) if h and not find_range(h)]
        role, company = "", ""
        if heads:
            first = heads[0]
            m = re.split(r"\s[-–—|@]\s|\sna\s|\sno\s|\sem\s|\sat\s", first, maxsplit=1)
            if len(m) == 1 and first.count(", ") == 1:  # "Estagiário de Automação, Empresa X"
                comma = first.split(", ")
                m = comma if _is_role(comma[0]) != _is_role(comma[1]) else m
            if len(m) == 2 and len(first) < 90:
                role, company = m[0].strip(), m[1].strip()
            else:
                role = first
                company = heads[1] if len(heads) > 1 and len(heads[1]) < 70 else ""
        if company and _is_role(company) and not _is_role(role):  # "Empresa X — Estagiário de Y"
            role, company = company, role
        used = set(head_lines[:2] if company and len(heads) > 1 and heads[1] in (company, role) else head_lines[:1])
        used |= {x for x in head_lines if find_range(x) and len(_strip_dates(x)) < 3}  # linha só com datas
        desc = "\n".join(_clean(x) for x in b if x not in used and _clean(x))
        if not (role or company) and not rng:
            continue
        out.append(Experience(role=role[:120], company=company[:120], start=rng[0] if rng else "",
                              end=rng[1] if rng else "", description=desc[:2000],
                              technologies=find_techs(_no_links(text))))
    return out


_TECH_LINE = re.compile(r"^(tecnologias?|stack|technologies|tech stack|ferramentas)\s*:")
_MONTH_YEAR_END = re.compile(r"(?:(?<![a-z])" + _MONTH_WORD + r"(?:[/ ]\d{4})?\s*(?:-|–|—|a|to)\s*)?(?<![a-z])"
                             + _MONTH_WORD + r"\s*(?:de\s*)?[/\-. ]?\s*\d{4}\s*$", re.I)


def _project_blocks(lines: list[str]) -> list[list[str]]:
    """Separa projetos mesmo sem linha vazia entre eles (comum em PDF): um projeto novo começa depois da linha
    "Tecnologias: …" do anterior ou numa linha de título que termina com mês/ano."""
    out = []
    for block in _blocks(lines):
        cur: list[str] = []
        in_tech = False
        for line in block:
            is_tech = bool(_TECH_LINE.match(fold(_clean(line))))
            # linha de tecnologias quebrada no PDF: continua enquanto a anterior não terminar com ponto
            after_tech = in_tech and not is_tech and cur[-1].rstrip().endswith(".")
            titled = (len(cur) > 1 and not _BULLET.match(line) and not is_tech and len(line) < 110
                      and bool(_MONTH_YEAR_END.search(fold(line))))
            if cur and (after_tech or titled):
                out.append(cur)
                cur, in_tech = [], False
            cur.append(line)
            in_tech = in_tech or is_tech
        if cur:
            out.append(cur)
    return out


def projects(lines: list[str]) -> list[Project]:
    out = []
    for b in _project_blocks(lines):
        name = _strip_dates(_MONTH_YEAR_END.sub("", _clean(b[0])))
        url_m = _URL.search(" ".join(b))
        name = _URL.sub("", name).strip(" -–—|:")
        if not name:
            continue
        desc = "\n".join(_clean(x) for x in b[1:] if _clean(x))
        url = url_m.group(1).rstrip(".,;)") if url_m else ""
        if url and not url.lower().startswith("http"):
            url = "https://" + url
        out.append(Project(name=name[:120], description=_URL.sub("", desc).strip()[:2000],
                           technologies=find_techs(_no_links("\n".join(b))), url=url))
    return out


def list_items(lines: list[str]) -> list[str]:
    items = []
    for line in lines:
        line = _clean(line)
        if not line:
            continue
        parts = re.split(r"\s*[;,•|]\s*", line) if len(line) > 60 or ";" in line or "•" in line else [line]
        items += [p.strip(" .") for p in parts if 1 < len(p.strip(" .")) <= 120]
    return items


_HOURS_ITEM = re.compile(r"[^,;()]+\(\s*\d+\s*(?:h|horas|hours)\s*\)", re.I)
_NOT_COURSE = re.compile(r"^(disponibilidade|availability|idiomas?|languages?)\b")


def certification_items(lines: list[str]) -> list[str]:
    """Um curso por linha; linha que começa em minúscula continua a anterior (quebra do PDF). Idiomas e
    disponibilidade que dividem a mesma seção ficam de fora."""
    joined: list[str] = []
    for raw in lines:
        line = _clean(raw)
        if not line:
            continue
        if joined and not _BULLET.match(raw) and line[0].islower():
            joined[-1] += " " + line
        else:
            joined.append(line)
    out = []
    for line in joined:
        f = fold(line)
        first_word = re.split(r"[^a-z]", f, maxsplit=1)[0]
        if _NOT_COURSE.match(f) or first_word in LANGS and any(w in f for w, _ in LANG_LEVELS):
            continue
        timed = _HOURS_ITEM.findall(line)
        items = [re.sub(r"^\s*(e|and)\s+", "", t) for t in timed] if len(timed) > 1 else re.split(r"\s*;\s*|\s*\|\s*", line)
        out += [i.strip(" .") for i in items if 1 < len(i.strip(" .")) <= 200]
    return out


def parse_resume(text: str, filename: str = "") -> ImportResult:
    sec = split_sections(text)
    # O título do currículo ("Estágio em QA…") e o nome do arquivo dizem o foco; sem isso, o app deduz pelo texto.
    headline = next((x for x in sec.get("header", [])[1:6] if x and not _EMAIL.search(x) and not _URL.search(x)), "")
    techs = technologies(text)
    tech_names = {fold(t.name) for t in techs}
    skills_raw = list_items(sec.get("skills", []))
    soft = [s for s in skills_raw if fold(s) not in tech_names and not find_techs(s) and len(s) <= 40]
    data = ResumeData(
        summary="\n".join(x for x in sec.get("summary", []) if x).strip()[:3000],
        experiences=experiences(sec.get("experiences", [])),
        education=education(sec.get("education", [])),
        projects=projects(sec.get("projects", [])),
        skills=soft[:40],
        technologies=techs,
        languages=languages(sec.get("languages", []), text),
        certifications=certification_items(sec.get("certifications", []))[:40],
        focus=title_focus(f"{re.sub(r'[_.]+', ' ', filename)} {headline.split('|')[0]}"),
        doc_language="en" if is_mostly_english(text) else "pt",
    )
    found = {"tecnologias": len(data.technologies), "experiencias": len(data.experiences),
             "formacoes": len(data.education), "projetos": len(data.projects), "idiomas": len(data.languages),
             "certificacoes": len(data.certifications)}
    warnings = []
    if not any(k in sec for k, _ in SECTIONS if k != "other"):
        warnings.append("Não reconheci os títulos das seções; só as tecnologias e idiomas foram lidos. "
                        "Confira e complete à mão.")
    if data.technologies:
        if all(t.level == "basico" for t in data.technologies):
            warnings.append("Todas as tecnologias entraram como \"Básico\" (o arquivo não diz o nível). "
                            "Ajuste o nível real de cada uma — isso pesa na nota.")
        else:
            warnings.append("Níveis lidos do arquivo onde estavam escritos; as demais tecnologias ficaram "
                            "\"Básico\". Confira.")
    else:
        warnings.append("Nenhuma tecnologia conhecida foi encontrada no texto. Adicione à mão.")
    if sec.get("experiences") and not data.experiences:
        warnings.append("Achei a seção de experiência mas não consegui separar as vagas; preencha à mão.")
    return ImportResult(data=data, warnings=warnings, found=found)


def import_file(filename: str, content: bytes) -> ImportResult:
    return parse_resume(extract_text(filename, content), filename.rsplit(".", 1)[0])
