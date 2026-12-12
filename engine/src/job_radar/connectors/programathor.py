"""Programathor (programathor.com.br): vagas de tecnologia, páginas públicas.

Termos de Serviço lidos em 07/12/2026: não proíbem acesso automatizado nem cópia das vagas; o robots.txt só
bloqueia /admin/, /user/, /users/ e /company/. A coleta lê a lista pública (/jobs, /jobs/page/N) e, para vagas
que não são Sênior, a página da vaga (dados estruturados JobPosting). Vaga Sênior entra só com os dados da lista
(a nota bloqueia Sênior de qualquer forma), o que poupa requisições.
"""

from __future__ import annotations

import html
import json
import re

from job_radar.intel import liveness
from job_radar.net.errors import NotFoundError, SourceUnavailable
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .ats import is_brazil_or_open
from .base import CollectResult, Connector, Query, RawPosting

BASE = "https://programathor.com.br"
MAX_PAGES = 10  # em 07/12/2026 eram 3 páginas (38 vagas)

_CARD = re.compile(r'<div class="cell-list[^"]*">\s*<a href="(/jobs/(\d+)-[^"]*)">(.*?)</a>', re.S)
_H3 = re.compile(r"<h3[^>]*>(.*?)</h3>", re.S)
_ICON = re.compile(r"<span><i class='([^']*)'></i>([^<]*)</span>")
_TAG = re.compile(r"<span class='tag-list[^']*'>([^<]*)</span>")
_BADGE = re.compile(r'<span class="(?:new-label|presential-only-badge)[^"]*">.*?</span>', re.S)
_JSONLD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
_SENIOR = re.compile(r"s[êe]nior|especialista", re.I)


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_list(page_html: str) -> list[dict]:
    """Cartões da lista: id, caminho, título, empresa, local, nível, contrato, tamanho, salário, tags."""
    out = []
    for path, job_id, body in _CARD.findall(page_html):
        h3 = _H3.search(body)
        if not h3:
            continue
        card = {"id": job_id, "path": path, "title": _text(_BADGE.sub(" ", h3.group(1))),
                "company": "", "location": "", "level": "", "contract": "", "size": "", "salary": "",
                "tags": [html.unescape(t).strip() for t in _TAG.findall(body)]}
        for icon, value in _ICON.findall(body):
            value = re.sub(r"\s+", " ", html.unescape(value)).strip()
            if "fa-briefcase" in icon:
                card["company"] = value
            elif "fa-map-marker" in icon:
                card["location"] = value
            elif "fa-chart-bar" in icon:
                card["level"] = value
            elif "fa-file-alt" in icon:
                card["contract"] = value
            elif "fa-building" in icon:
                card["size"] = value
            elif "fa-money" in icon or value.startswith(("R$", "Até R$", "USD")):
                card["salary"] = value
        out.append(card)
    return out


def job_posting(page_html: str) -> dict | None:
    """O JobPosting (schema.org) da página da vaga."""
    for raw in _JSONLD.findall(page_html):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def to_posting(card: dict, jp: dict | None) -> RawPosting:
    facts = [f"{k}: {v}" for k, v in (("Nível", card["level"]), ("Contrato", card["contract"]),
                                     ("Empresa", card["size"]), ("Salário", card["salary"])) if v]
    if card["tags"]:
        facts.append("Tecnologias: " + ", ".join(card["tags"]))
    summary = "\n".join(facts)
    description = summary
    posted = None
    company = card["company"]
    if jp:
        description = f"{jp.get('description') or ''}\n\n{summary}".strip()
        posted = jp.get("datePosted")
        company = company or ((jp.get("hiringOrganization") or {}).get("name") or "")
    return RawPosting(
        source_job_id=card["id"],
        title=card["title"],
        url=BASE + card["path"],
        company=company,
        location=card["location"],
        description=description,
        posted_at=posted,
        raw={"level": card["level"], "contract": card["contract"], "tags": card["tags"],
             "valid_through": (jp or {}).get("validThrough"), "detail": jp is not None},
    )


class ProgramathorConnector(Connector):
    id, name, tier, mode, kind = "programathor", "Programathor", 1, "auto", "board"
    # A lista pública só mostra vagas abertas (a empresa paga por período; vencida some da lista).
    listing_confirms_active = True

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        return [Query(term="todas as vagas")]  # ~40 vagas no total: a lista inteira cabe em poucas páginas

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        url = f"{BASE}/jobs" if page == 1 else f"{BASE}/jobs/page/{page}"
        resp = await http.get(url)
        cards = parse_list(resp.text)
        postings = []
        for card in cards:
            if not is_brazil_or_open([card["location"]]):
                continue
            jp = None
            if not _SENIOR.search(card["level"]):
                try:
                    jp = job_posting((await http.get(BASE + card["path"])).text)
                except NotFoundError:
                    continue  # saiu do ar entre a lista e o detalhe
                except SourceUnavailable:
                    jp = None  # fica com os dados da lista
            postings.append(to_posting(card, jp))
        has_more = bool(cards) and f'href="/jobs/page/{page + 1}"' in resp.text and page < MAX_PAGES
        return CollectResult(postings, has_more=has_more)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        # A página da vaga tem validThrough (JobPosting) e botão de candidatura: a análise padrão já usa os dois.
        return await liveness.check(url, title, http)
