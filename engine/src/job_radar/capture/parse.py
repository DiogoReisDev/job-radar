"""Do texto copiado (Ctrl+A numa página de vaga) para cargo, empresa, local e descrição.

A página inteira vem junto (menus, rodapé, "vagas semelhantes"). As regras tiram esse ruído e acham o cargo pela
1ª linha curta com cara de cargo. Quando erram, o usuário corrige na telinha antes de salvar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from job_radar.intel.keywords import fold

MAX_DESCRIPTION = 60_000

_URL = re.compile(r"^https?://\S+$")
_ROLE = re.compile(
    r"\b(estagi\w*|junior|jr\.?|trainee|aprendiz|desenvolvedor\w*|developer|programador\w*|engenheir\w*|engineer|"
    r"analista|analyst|intern(ship)?|qa|tester|testes|software|backend|back-end|front-?end|full ?stack|dados|data|"
    r"devops|rpa|automacao|suporte|tecnico|cientista|arquitet\w*|especialista|assistente|auxiliar)\b")
_MARKERS = ("requisitos", "responsabilidades", "atribuicoes", "qualificacoes", "beneficios", "atividades",
            "sobre a vaga", "descricao da vaga", "experiencia", "conhecimentos", "diferenciais", "about the job",
            "requirements", "responsibilities", "qualifications", "what you'll do", "you will", "candidat",
            "job description", "o que esperamos", "o que voce vai fazer")
# Linhas de menu/botões das plataformas (comparadas sem acento e minúsculas).
_NAV = {
    "pular para conteudo principal", "pular para o conteudo principal", "inicio", "minha rede", "vagas", "mensagens",
    "notificacoes", "eu", "para negocios", "pesquisar", "candidatar-se", "candidatura simplificada", "salvar",
    "salva", "mais", "compartilhar", "denunciar vaga", "seguir", "mensagem", "voltar", "fechar", "menu", "entrar",
    "cadastre-se", "criar conta", "ver mais", "exibir mais", "mostrar mais", "... mais", "home", "jobs", "messaging",
    "notifications", "me", "apply", "easy apply", "save", "share", "follow", "sign in", "join now", "skip to main content",
    "candidatar", "candidatar-se a vaga", "quero me candidatar", "enviar candidatura", "premium", "experimente o premium",
}
_META = re.compile(r"^(efetivo|clt|pj|estagio|tempo integral|meio periodo|temporario|full[- ]time|part[- ]time|"
                   r"contract|internship|presencial|remoto|hibrido|remote|hybrid|on-?site|\d+ candidat\w*|"
                   r"ha \d+ \w+|publicad\w*.*|mais de \d+.*)$")
_MODALITY = re.compile(r"\b(remoto|remota|remote|hibrido|hibrida|hybrid|presencial|on-?site|brasil|brazil)\b")
_LOC = re.compile(r"(\b[A-ZÀ-Ú][\wÀ-ú.' ]+[,/-]\s*(AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|"
                  r"SC|SP|SE|TO)\b)")
# Onde começa o texto da vaga aberta. Na página de busca (lista à esquerda + vaga à direita), o Ctrl+A copia
# a lista inteira antes; o cargo certo é o mais próximo ANTES deste cabeçalho.
_DETAIL = ("sobre a vaga", "about the job", "descricao da vaga", "job description", "descricao do cargo",
           "detalhes da vaga")
_NOT_TITLE = ("competencias", "habilidades", "skills", "conheca", "meet the", "vagas de", "vagas para", "pesquis",
              "buscar", "resultados", "alerta", "sua pesquisa", "voce tem", "mais vagas")
_FOOTER = ("sobre a empresa", "vagas semelhantes", "mais vagas", "pessoas tambem viram", "about the company",
           "similar jobs", "more jobs", "vagas recomendadas", "outras vagas", "veja mais vagas", "ajuda", "acessibilidade",
           "politica de privacidade", "termos de uso", "linkedin corporation", "© ")


@dataclass
class Draft:
    title: str
    company: str
    location: str
    description: str


def is_url(text: str) -> bool:
    t = text.strip()
    return bool(_URL.match(t)) and bool(urlsplit(t).netloc) and "\n" not in t


def looks_like_job(text: str) -> bool:
    t = fold(text)
    if len(t) < 250:
        return False
    hits = sum(1 for m in _MARKERS if m in t)
    return hits >= 2


def _clean_lines(text: str) -> list[str]:
    out = []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if len(line) < 2 or fold(line) in _NAV or re.fullmatch(r"[\d.,]+\+?", line):
            continue
        if re.fullmatch(r"\d+\s+(notificac\w*|mensage\w*|novas?)", fold(line)):
            continue
        out.append(line)
    return out


def _is_place(seg: str) -> bool:
    return bool(_LOC.search(seg) or _MODALITY.search(fold(seg)))


def _is_title(line: str) -> bool:
    f = fold(line)
    return (6 <= len(line) <= 120 and not line.endswith(":") and bool(_ROLE.search(f))
            and not f.startswith(_NOT_TITLE) and not _is_place(line))


def _is_company(line: str) -> bool:
    f = fold(line)
    return (2 <= len(line) <= 80 and not _ROLE.search(f) and not _META.match(f) and not _is_place(line)
            and not re.match(r"^\d", line) and not line.endswith(":") and fold(line) not in _NAV)


def _segments(line: str) -> list[str]:
    return [s.strip() for s in re.split(r"\s+[·•|]\s+", line) if s.strip()]


def _title_index(lines: list[str]) -> int | None:
    """Cargo da vaga aberta: o mais próximo antes do cabeçalho da descrição ("Sobre a vaga"); sem cabeçalho,
    a 1ª linha com cara de cargo."""
    detail = next((i for i, line in enumerate(lines) if fold(line).rstrip(":").strip() in _DETAIL), None)
    if detail is not None:
        for i in range(detail - 1, max(-1, detail - 41), -1):
            if _is_title(lines[i]):
                return i
    return next((i for i, line in enumerate(lines[:80]) if _is_title(line)), None)


def extract(text: str) -> Draft:
    lines = _clean_lines(text)
    t_idx = _title_index(lines)
    if t_idx is None:
        return Draft(title=lines[0][:120] if lines else "", company="", location="",
                     description="\n".join(lines)[:MAX_DESCRIPTION])
    title = lines[t_idx]

    company = ""
    near_after = lines[t_idx + 1:t_idx + 4]
    near_before = list(reversed(lines[max(0, t_idx - 3):t_idx]))
    for line in near_after + near_before:
        seg = _segments(line)[0]
        if _is_company(seg):
            company = seg
            break

    places: list[str] = []
    for line in lines[max(0, t_idx - 2):t_idx + 7]:
        for seg in _segments(line):
            if seg != company and seg != title and _is_place(seg) and len(seg) <= 80 and seg not in places:
                places.append(seg)
    location = " · ".join(places[:2])

    end = len(lines)
    for i in range(t_idx + 3, len(lines)):
        f = fold(lines[i])
        if any(f.startswith(m) for m in _FOOTER):
            end = i
            break
    description = "\n".join(lines[t_idx:end])[:MAX_DESCRIPTION]
    return Draft(title=title, company=company, location=location, description=description)
