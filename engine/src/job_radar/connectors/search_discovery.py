"""Buscador (decisão D4): descobre quadros Greenhouse/Lever/Ashby de empresas que não estão na tela Empresas.

- Usa uma API de busca oficial com chave própria do usuário (`SEARCH_API_KEY` no `.env`; provedor em
  `SEARCH_API_PROVIDER`, hoje só `brave` — Brave Search API). Sem chave, a fonte não entra na busca.
- Uma consulta por ATS (3 por busca), com os cargos do perfil: `site:jobs.lever.co (júnior OR estágio …)
  (desenvolvedor OR QA …) (Brasil OR remoto)`. Nada pessoal vai na consulta (nem cidade, nem currículo).
- Resultado do buscador é só **descoberta**: dos links achados sai o quadro da empresa; as vagas vêm sempre da
  API oficial do ATS (os mesmos conectores de `ats.py`), com o mesmo filtro de Brasil e a mesma validação.
- Quadros já cadastrados na tela Empresas ficam de fora (o conector do ATS já busca neles).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

from job_radar.core.config import env
from job_radar.intel import liveness
from job_radar.net.errors import FetchError, NotFoundError, SourceBlocked
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .ats import ATS_CONNECTORS
from .base import CollectResult, Connector, ConnectorError, Query, RawPosting
from .queries import search_terms

log = logging.getLogger(__name__)

BRAVE_API = "https://api.search.brave.com/res/v1/web/search"
SITES = {"greenhouse": "greenhouse.io", "lever": "jobs.lever.co", "ashby": "jobs.ashbyhq.com"}
MAX_BOARDS_PER_QUERY = 8  # cada quadro novo = 1 ou mais requisições à API do ATS
MAX_ROLE_WORDS = 6
_LEVEL = re.compile(r"\b(?:j[uú]nior|jr|est[aá]gio|trainee)\b\.?", re.I)
_RESERVED = {"embed", "jobs", "v1", "boards", "api", "job_app", "search"}
_PATHS = {
    "greenhouse": re.compile(r"^/([\w.-]+)/jobs/\d+", re.I),
    "lever": re.compile(r"^/([\w.-]+)/[0-9a-f-]{36}", re.I),
    "ashby": re.compile(r"^/([\w.%-]+)/[0-9a-f-]{36}", re.I),
}

KnownBoards = Callable[[], set[tuple[str, str]]]


def provider_ready() -> bool:
    return bool(env("SEARCH_API_KEY")) and (env("SEARCH_API_PROVIDER") or "brave").lower() == "brave"


def board_from_url(ats: str, url: str) -> str | None:
    """Quadro da empresa a partir do link de uma vaga achado pelo buscador."""
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if not host.endswith(SITES[ats]):
        return None
    if ats == "greenhouse" and "for" in parse_qs(parts.query):  # boards.greenhouse.io/embed/job_app?for=empresa
        board = parse_qs(parts.query)["for"][0]
    else:
        m = _PATHS[ats].match(parts.path)
        board = m.group(1) if m else None
    if not board or board.lower() in _RESERVED:
        return None
    return board.lower()


def roles(profile: Profile) -> list[str]:
    """Cargos do perfil sem o nível (o nível vai em outro grupo da consulta)."""
    out: list[str] = []
    for term in search_terms(profile):
        r = " ".join(_LEVEL.sub(" ", term).split())
        if r and r.lower() not in {o.lower() for o in out}:
            out.append(r)
    return out[:MAX_ROLE_WORDS]


def build_query(ats: str, profile: Profile) -> str:
    levels = []
    if "estagio" in profile.seniorities:
        levels += ["estágio", "intern"]
    if "junior" in profile.seniorities:
        levels += ["júnior", "junior"]
    if "trainee" in profile.seniorities:
        levels.append("trainee")
    parts = [f"site:{SITES[ats]}"]
    if levels:
        parts.append("(" + " OR ".join(levels) + ")")
    rs = roles(profile)
    if rs:
        parts.append("(" + " OR ".join(f'"{r}"' if " " in r else r for r in rs) + ")")
    parts.append("(Brasil OR Brazil OR remoto)")
    return " ".join(parts)


class SearchDiscoveryConnector(Connector):
    id, name, tier, mode, kind = "buscador", "Buscador (quadros novos de ATS)", 4, "auto", "ats"
    # As vagas vêm da API oficial do ATS: estar lá confirma que estão abertas.
    listing_confirms_active = True

    def __init__(self, known_boards: KnownBoards | None = None):
        self._known = known_boards or (lambda: set())

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        return [Query(term=build_query(ats, profile), extra={"ats": ats}) for ats in SITES]

    async def _search(self, q: str, http: HttpClient) -> list[str]:
        key = env("SEARCH_API_KEY")
        if not key:
            raise ConnectorError("Buscador sem chave: preencha SEARCH_API_KEY no .env (Brave Search API).")
        try:
            data = await http.get_json(BRAVE_API, params={"q": q, "count": 20, "freshness": "pm"},
                                       headers={"X-Subscription-Token": key, "Accept": "application/json"})
        except SourceBlocked as exc:
            raise ConnectorError("O buscador recusou a chave (confira SEARCH_API_KEY no .env).") from exc
        results = ((data or {}).get("web") or {}).get("results") if isinstance(data, dict) else None
        if results is None:
            return []
        return [r.get("url") or "" for r in results if isinstance(r, dict)]

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        ats = str(query.extra.get("ats") or "")
        if ats not in SITES:
            raise ConnectorError("Consulta do buscador sem ATS.")
        known = {b for a, b in self._known() if a == ats}
        boards: list[str] = []
        for url in await self._search(query.term, http):
            b = board_from_url(ats, url)
            if b and b not in known and b not in boards:
                boards.append(b)
        out: list[RawPosting] = []
        conn = ATS_CONNECTORS[ats](lambda: [])
        for board in boards[:MAX_BOARDS_PER_QUERY]:
            company = board.replace("-", " ").replace("_", " ").title()
            sub = Query(term=company, extra={"board": board})
            try:
                for p in range(1, 6):
                    res = await conn.collect(sub, p, http)
                    for posting in res.postings:
                        posting.raw = {**posting.raw, "discovered_by": "buscador", "ats": ats, "board": board}
                    out.extend(res.postings)
                    if not res.has_more:
                        break
            except NotFoundError:
                continue  # link antigo de quadro que não existe mais
            except FetchError as exc:
                log.info("Buscador: quadro %s/%s não lido (%s)", ats, board, exc)
        log.info("Buscador (%s): %s quadros novos, %s vagas", ats, len(boards[:MAX_BOARDS_PER_QUERY]), len(out))
        return CollectResult(out, has_more=False, total_pages=1)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        host = urlsplit(url).netloc.lower()
        for ats, site in SITES.items():
            if host.endswith(site):
                return await ATS_CONNECTORS[ats](lambda: []).validate(url, title, http)
        return await liveness.check(url, title, http)
