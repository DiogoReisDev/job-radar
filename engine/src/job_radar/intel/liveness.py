"""Validação de atividade: a vaga ainda está aberta?

Cinco estados, decididos por evidências (nunca "abriu = ativa"):
  ativa_confirmada · provavelmente_ativa · nao_confirmada · expirada · link_invalido
Antes da checagem a vaga fica `pendente`; vagas que nem entram na lista principal (nota baixa
ou bloqueio) ficam `nao_verificada`, para não gastar requisições à toa.
Curtidas, visualizações e comentários nunca contam.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from job_radar.net.errors import FetchError, NotFoundError, RobotsDisallowed, SourceBlocked
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings

from .keywords import fold
from .normalize import html_to_text, parse_date, registrable_domain

ACTIVE_STATES = ("ativa_confirmada", "provavelmente_ativa", "nao_confirmada")
DEAD_STATES = ("expirada", "link_invalido")
PENDING = "pendente"
NOT_CHECKED = "nao_verificada"
STATE_LABEL = {
    "ativa_confirmada": "Ativa (confirmada)", "provavelmente_ativa": "Provavelmente ativa",
    "nao_confirmada": "Não confirmada", "expirada": "Expirada", "link_invalido": "Link inválido",
    PENDING: "Validando", NOT_CHECKED: "Não verificada",
}

CLOSED_PHRASES = [
    "vaga encerrada", "vaga expirada", "vaga finalizada", "vaga preenchida", "vaga nao esta mais disponivel",
    "esta vaga nao esta mais disponivel", "essa vaga nao esta mais disponivel", "vaga indisponivel",
    "inscricoes encerradas", "candidaturas encerradas", "processo seletivo encerrado", "processo encerrado",
    "nao esta mais aceitando candidaturas", "nao aceita mais candidaturas", "a vaga que voce procura nao existe",
    "this job is no longer available", "job is no longer available", "no longer accepting applications",
    "position has been filled", "this position is closed", "this job has expired", "job has been closed",
    "the job you are looking for is no longer open", "job not found", "posting has been closed",
]
APPLY_MARKERS = [
    "candidatar-se", "candidatar se", "candidate-se", "quero me candidatar", "inscreva-se", "enviar candidatura",
    "aplicar para a vaga", "apply now", "apply for this job", "apply for this position", "submit application",
    "submit your application", 'type="file"', "<form",
]
GENERIC_PATHS = {"", "/", "/vagas", "/jobs", "/careers", "/carreiras", "/trabalhe-conosco", "/search", "/busca",
                 "/oportunidades", "/home", "/404", "/not-found"}
# Para onde páginas de carreira costumam redirecionar legitimamente.
ATS_DOMAINS = {"greenhouse.io", "lever.co", "gupy.io", "ashbyhq.com", "myworkdayjobs.com", "smartrecruiters.com",
               "workable.com", "recruitee.com", "breezy.hr", "kenoby.com", "solides.com.br", "inhire.app",
               "pandape.com.br", "abler.com.br", "quickin.io"}
_STOP = {"de", "da", "do", "das", "dos", "em", "para", "com", "and", "the", "for", "vaga", "junior", "senior", "pleno"}


@dataclass
class Verdict:
    state: str
    evidence: list[str] = field(default_factory=list)


def _jsonld_valid_through(body: str) -> datetime | None:
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', body, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except ValueError:
            continue
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                if "@graph" in item:
                    stack.append(item["@graph"])
                kind = item.get("@type")
                if (kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind)) and item.get("validThrough"):
                    return parse_date(str(item["validThrough"]))
    return None


def _title_present(title: str, text: str) -> bool:
    words = [w for w in re.findall(r"\w+", fold(title)) if len(w) >= 3 and w not in _STOP and not w.isdigit()]
    if not words:
        return False
    t = fold(text)
    return sum(1 for w in words if w in t) / len(words) >= 0.6


def analyze(url: str, final_url: str, body: str, title: str, now: datetime | None = None) -> Verdict:
    """Classifica a página (já baixada) de uma vaga."""
    now = now or datetime.now(UTC)
    src, dst = urlsplit(url), urlsplit(final_url)
    if dst.netloc and src.netloc and registrable_domain(dst.netloc) != registrable_domain(src.netloc):
        dst_domain = registrable_domain(dst.netloc)
        if dst_domain not in ATS_DOMAINS:
            return Verdict("link_invalido", [f"O link redireciona para outro site ({dst.netloc})."])
    src_path, dst_path = src.path.rstrip("/").lower(), dst.path.rstrip("/").lower()
    if dst_path != src_path and (dst_path in GENERIC_PATHS) and src_path not in GENERIC_PATHS:
        return Verdict("expirada", ["O link da vaga agora leva para uma página genérica de vagas."])

    text = html_to_text(body)
    ftext = fold(text)
    for phrase in CLOSED_PHRASES:
        if phrase in ftext:
            return Verdict("expirada", [f'A página diz "{phrase}".'])

    valid_through = _jsonld_valid_through(body)
    raw = fold(body[:400_000])
    has_apply = any(m in raw for m in APPLY_MARKERS)
    if valid_through is not None and valid_through < now:
        return Verdict("expirada", [f"Os dados da vaga dizem que ela vale até {valid_through.date().isoformat()}."])
    present = _title_present(title, text)
    if valid_through is not None and has_apply:
        return Verdict("ativa_confirmada", [f"Os dados da vaga dizem que ela vale até {valid_through.date().isoformat()}",
                                            "e há botão ou formulário de candidatura."])
    if present and has_apply:
        return Verdict("provavelmente_ativa", ["A página mostra a vaga e um botão ou formulário de candidatura."])
    if present:
        return Verdict("nao_confirmada", ["A página mostra a vaga, mas não encontrei como se candidatar."])
    if len(ftext) < 400:
        return Verdict("nao_confirmada", ["A página é montada por script; não dá para ler o conteúdo sem um navegador."])
    return Verdict("nao_confirmada", ["A página abriu, mas não encontrei o título da vaga nela."])


async def check(url: str, title: str, http: HttpClient) -> Verdict:
    """Baixa a página da vaga (respeitando robots, limite e cache HTTP) e classifica."""
    try:
        resp = await http.get(url)
    except NotFoundError as exc:
        return Verdict("link_invalido", [exc.message])
    except (SourceBlocked, RobotsDisallowed) as exc:
        return Verdict("nao_confirmada", [f"Verificação automática não permitida: {exc.message}"])
    except FetchError as exc:
        return Verdict("nao_confirmada", [f"Não foi possível acessar agora: {exc.message}"])
    return analyze(url, str(resp.url), resp.text, title)


def listed_in_official_api(source_name: str) -> Verdict:
    return Verdict("ativa_confirmada", [f"Listada agora na API oficial ({source_name})."])


def apply_age_rule(v: Verdict, posted_at: str | None, first_found_at: str, now: datetime | None = None) -> Verdict:
    """Sem data, vista pela primeira vez há mais de 45 dias e sem confirmação oficial: no máximo 'não confirmada'."""
    if v.state != "provavelmente_ativa" or posted_at:
        return v
    first = parse_date(first_found_at)
    if first and (now or datetime.now(UTC)) - first > timedelta(days=45):
        return Verdict("nao_confirmada", [*v.evidence, "Sem data de publicação e vista pela primeira vez há mais de 45 dias."])
    return v


def ttl_hours(state: str, settings: AppSettings) -> int:
    return {
        "ativa_confirmada": settings.ttl_confirmed_hours, "provavelmente_ativa": settings.ttl_probable_hours,
        "nao_confirmada": settings.ttl_unconfirmed_hours,
    }.get(state, settings.ttl_dead_hours)
