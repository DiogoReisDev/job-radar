"""Conectores das APIs públicas de vagas dos ATS: Greenhouse, Lever e Ashby (docs/PLATFORMS.md).

- Uma consulta = o quadro de uma empresa (tela Empresas: ATS + identificador do quadro).
- Só leitura de vagas publicadas; sem login, sem chave, sem cookies.
- Vagas claramente fora do Brasil (ex.: Cidade do México, Miami) são deixadas de fora já na coleta,
  como o filtro de local que um site de vagas aplicaria; vaga sem local, remota ou LATAM entra.
- Estar na listagem oficial confirma que a vaga está aberta (`listing_confirms_active`).
"""

from __future__ import annotations

import html
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from job_radar.intel import liveness
from job_radar.intel.keywords import fold
from job_radar.intel.normalize import parse_place
from job_radar.net.errors import NotFoundError
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, Profile

from .base import CollectResult, Connector, ConnectorError, Query, RawPosting

log = logging.getLogger(__name__)

GREENHOUSE_API = "https://boards-api.greenhouse.io/v1/boards"
LEVER_API = "https://api.lever.co/v0/postings"
ASHBY_API = "https://api.ashbyhq.com/posting-api/job-board"
LEVER_PAGE = 100

# (empresa, identificador do quadro) das empresas ativas que usam este ATS
BoardsProvider = Callable[[], list[tuple[str, str]]]


_BOARD_URL = re.compile(r"(?:greenhouse\.io|lever\.co|ashbyhq\.com)/(?:v\d+/boards/|v0/postings/|posting-api/job-board/)?"
                        r"([\w.-]+)", re.I)


def clean_board(board: str) -> str:
    """Aceita o identificador ou o link do quadro: 'https://jobs.lever.co/empresa/...' -> 'empresa'."""
    board = (board or "").strip()
    if "/" in board or "." in board:
        m = _BOARD_URL.search(board)
        if m:
            return m.group(1)
    return board.strip("/ ")


# ---------------------------------------------------------------- local: Brasil ou não?

_BR_WORDS = re.compile(r"\b(brasil|brazil|latam|latin america|america latina|south america|americas)\b")
_BR_STATE = re.compile(r"(?:^|[,\-/|(])\s*(ac|al|ap|am|ba|ce|df|es|go|ma|mt|ms|mg|pa|pb|pr|pe|pi|rj|rn|rs|ro|rr|sc|"
                       r"sp|se|to)\b")
_FOREIGN = re.compile(
    r"\b(mexico|cdmx|guadalajara|monterrey|bogota|medellin|colombia|argentina|buenos aires|chile|santiago de chile|"
    r"peru|lima|uruguay|montevideo|united states|usa|estados unidos|canada|toronto|vancouver|miami|new york|"
    r"san francisco|palo alto|california|florida|virginia|texas|seattle|boston|london|united kingdom|england|"
    r"portugal|lisboa|lisbon|spain|espana|madrid|barcelona|germany|berlin|munich|zurich|switzerland|france|paris|"
    r"india|bangalore|bengaluru|singapore|dublin|ireland|amsterdam|netherlands|poland|warsaw|israel|tel aviv|"
    r"japan|tokyo|australia|sydney)\b")
_BR_COUNTRY = {"br", "bra", "brazil", "brasil"}


def is_brazil_or_open(texts: list[str], countries: list[str | None] | None = None) -> bool:
    """True se algum local é no Brasil, ou se nada indica outro país (vaga remota/sem local entra)."""
    countries = [fold(c) for c in (countries or []) if c]
    if any(c in _BR_COUNTRY for c in countries):
        return True
    t = fold(" | ".join(x for x in texts if x))
    if _BR_WORDS.search(t) or _BR_STATE.search(t) or parse_place(t, "", "").city:
        return True
    if countries:  # só países conhecidos e nenhum é o Brasil
        return False
    return not _FOREIGN.search(t)


def _iso_from_ms(ms: object) -> str | None:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, UTC).isoformat(timespec="seconds")  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


_MODALITY = {"remote": "Remoto", "hybrid": "Híbrido", "onsite": "Presencial", "on-site": "Presencial"}
_EMPLOYMENT = {"intern": "Estágio", "fulltime": "Tempo integral", "full time": "Tempo integral",
               "parttime": "Meio período", "part time": "Meio período", "contract": "Contrato (PJ/temporário)",
               "temporary": "Temporário"}


def _with_modality(location: str, workplace: str | None) -> str:
    mod = _MODALITY.get(fold(workplace or "").replace("_", ""))
    return f"{location} · {mod}" if mod and mod.lower() not in fold(location) else location


# ---------------------------------------------------------------- base

class AtsConnector(Connector):
    tier = 3
    kind = "ats"
    listing_confirms_active = True
    ats = ""

    def __init__(self, boards: BoardsProvider, name: str = ""):
        self._boards = boards
        if name:
            self.name = name

    def build_queries(self, profile: Profile, settings: AppSettings) -> list[Query]:
        return [Query(term=company, extra={"board": clean_board(board)}) for company, board in self._boards()
                if clean_board(board)]

    @staticmethod
    def board_of(query: Query) -> str:
        board = clean_board(str(query.extra.get("board") or ""))
        if not board:
            raise ConnectorError("Empresa sem identificador do quadro (tela Empresas).")
        return board

    async def count(self, board: str, http: HttpClient) -> int:
        """Quantas vagas o quadro tem agora (para descobrir/verificar o quadro). 404 = NotFoundError."""
        raise NotImplementedError


# ---------------------------------------------------------------- Greenhouse

class GreenhouseConnector(AtsConnector):
    id, name, ats = "greenhouse", "Greenhouse (empresas)", "greenhouse"

    async def _jobs(self, board: str, http: HttpClient, content: bool) -> list[dict]:
        data = await http.get_json(f"{GREENHOUSE_API}/{board}/jobs", params={"content": "true"} if content else None)
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise ConnectorError("Greenhouse respondeu num formato inesperado.")
        return data["jobs"]

    async def count(self, board: str, http: HttpClient) -> int:
        return len(await self._jobs(board, http, content=False))

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        board = self.board_of(query)
        out: list[RawPosting] = []
        for j in await self._jobs(board, http, content=True):
            loc = (j.get("location") or {}).get("name") or ""
            offices = [o.get("location") or o.get("name") or "" for o in j.get("offices") or []]
            if not is_brazil_or_open([loc, *offices]):
                continue
            url = j.get("absolute_url") or f"https://job-boards.greenhouse.io/{board}/jobs/{j['id']}"
            out.append(RawPosting(
                source_job_id=f"{board}:{j['id']}", title=(j.get("title") or "").strip(), url=url,
                company=(j.get("company_name") or query.term).strip(), location=loc.strip(),
                description=html.unescape(j.get("content") or ""), posted_at=j.get("first_published") or j.get("updated_at"),
                apply_url=url,
                raw={"ats": "greenhouse", "board": board, "id": j["id"], "updated_at": j.get("updated_at"),
                     "departments": [d.get("name") for d in j.get("departments") or []]},
            ))
        return CollectResult(out, has_more=False, total_pages=1)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        m = re.search(r"greenhouse\.io/([\w-]+)/jobs/(\d+)", url)
        if not m:
            return await liveness.check(url, title, http)
        try:
            await http.get_json(f"{GREENHOUSE_API}/{m.group(1)}/jobs/{m.group(2)}")
        except NotFoundError:
            return liveness.Verdict("expirada", ["A vaga não está mais na API oficial do Greenhouse."])
        return liveness.Verdict("ativa_confirmada", ["Listada agora na API oficial do Greenhouse."])


# ---------------------------------------------------------------- Lever

class LeverConnector(AtsConnector):
    id, name, ats = "lever", "Lever (empresas)", "lever"

    async def _page(self, board: str, page: int, http: HttpClient) -> list[dict]:
        data = await http.get_json(f"{LEVER_API}/{board}",
                                   params={"mode": "json", "skip": (page - 1) * LEVER_PAGE, "limit": LEVER_PAGE})
        if not isinstance(data, list):
            raise ConnectorError("Lever respondeu num formato inesperado.")
        return data

    async def count(self, board: str, http: HttpClient) -> int:
        total, page = 0, 1
        while True:
            items = await self._page(board, page, http)
            total += len(items)
            if len(items) < LEVER_PAGE or page >= 20:
                return total
            page += 1

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        board = self.board_of(query)
        items = await self._page(board, page, http)
        out: list[RawPosting] = []
        for j in items:
            cat = j.get("categories") or {}
            locs = [cat.get("location") or "", *(cat.get("allLocations") or [])]
            if not is_brazil_or_open(locs, [j.get("country")]):
                continue
            parts = [j.get("description") or j.get("descriptionPlain") or ""]
            parts += [f"<h3>{li.get('text', '')}</h3><ul>{li.get('content', '')}</ul>" for li in j.get("lists") or []]
            parts.append(j.get("additional") or "")
            if cat.get("commitment"):
                parts.append(f"<p>Tipo de contratação: {_EMPLOYMENT.get(fold(cat['commitment']), cat['commitment'])}</p>")
            url = j.get("hostedUrl") or f"https://jobs.lever.co/{board}/{j['id']}"
            out.append(RawPosting(
                source_job_id=f"{board}:{j['id']}", title=(j.get("text") or "").strip(), url=url,
                company=query.term, location=_with_modality(cat.get("location") or "", j.get("workplaceType")),
                description="\n".join(parts), posted_at=_iso_from_ms(j.get("createdAt")),
                apply_url=j.get("applyUrl") or url,
                raw={"ats": "lever", "board": board, "id": j["id"], "team": cat.get("team"),
                     "commitment": cat.get("commitment"), "country": j.get("country")},
            ))
        return CollectResult(out, has_more=len(items) >= LEVER_PAGE and page < 20, total_pages=None)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        m = re.search(r"jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{36})", url, re.I)
        if not m:
            return await liveness.check(url, title, http)
        try:
            await http.get_json(f"{LEVER_API}/{m.group(1)}/{m.group(2)}")
        except NotFoundError:
            return liveness.Verdict("expirada", ["A vaga não está mais na API oficial da Lever."])
        return liveness.Verdict("ativa_confirmada", ["Listada agora na API oficial da Lever."])


# ---------------------------------------------------------------- Ashby

@dataclass
class _Place:
    name: str
    country: str | None


def _ashby_places(j: dict) -> list[_Place]:
    def one(name: str, address: dict | None) -> _Place:
        pa = (address or {}).get("postalAddress") or {}
        label = name or ", ".join(x for x in (pa.get("addressLocality"), pa.get("addressRegion")) if x)
        return _Place(label, pa.get("addressCountry"))

    places = [one(j.get("location") or "", j.get("address"))]
    places += [one(s.get("location") or "", s.get("address")) for s in j.get("secondaryLocations") or []]
    return places


class AshbyConnector(AtsConnector):
    id, name, ats = "ashby", "Ashby (empresas)", "ashby"

    async def _jobs(self, board: str, http: HttpClient) -> list[dict]:
        data = await http.get_json(f"{ASHBY_API}/{board}", params={"includeCompensation": "true"})
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise ConnectorError("Ashby respondeu num formato inesperado.")
        return [j for j in data["jobs"] if j.get("isListed", True)]

    async def count(self, board: str, http: HttpClient) -> int:
        return len(await self._jobs(board, http))

    async def collect(self, query: Query, page: int, http: HttpClient) -> CollectResult:
        board = self.board_of(query)
        out: list[RawPosting] = []
        for j in await self._jobs(board, http):
            places = _ashby_places(j)
            if not is_brazil_or_open([p.name for p in places], [p.country for p in places]):
                continue
            br = next((p for p in places if fold(p.country or "") in _BR_COUNTRY), places[0])
            desc = j.get("descriptionHtml") or j.get("descriptionPlain") or ""
            comp = (j.get("compensation") or {}).get("compensationTierSummary")
            if comp and j.get("shouldDisplayCompensationOnJobPostings", True):
                desc += f"<p>Remuneração: {comp}</p>"
            if j.get("employmentType"):
                desc += f"<p>Tipo de contratação: {_EMPLOYMENT.get(fold(j['employmentType']), j['employmentType'])}</p>"
            url = j.get("jobUrl") or f"https://jobs.ashbyhq.com/{board}/{j['id']}"
            out.append(RawPosting(
                source_job_id=f"{board}:{j['id']}", title=(j.get("title") or "").strip(), url=url,
                company=query.term, location=_with_modality(br.name, j.get("workplaceType")), description=desc,
                posted_at=j.get("publishedAt"), apply_url=j.get("applyUrl") or url,
                raw={"ats": "ashby", "board": board, "id": j["id"], "team": j.get("team"),
                     "employment": j.get("employmentType"), "countries": sorted({p.country or "" for p in places})},
            ))
        return CollectResult(out, has_more=False, total_pages=1)

    async def validate(self, url: str, title: str, http: HttpClient) -> liveness.Verdict:
        m = re.search(r"jobs\.ashbyhq\.com/([\w.-]+)/([0-9a-f-]{36})", url, re.I)
        if not m:
            return await liveness.check(url, title, http)
        try:
            ids = {j.get("id") for j in await self._jobs(m.group(1), http)}
        except NotFoundError:
            return liveness.Verdict("link_invalido", ["O quadro da empresa não existe mais na Ashby."])
        if m.group(2) in ids:
            return liveness.Verdict("ativa_confirmada", ["Listada agora na API oficial da Ashby."])
        return liveness.Verdict("expirada", ["A vaga não está mais na API oficial da Ashby."])


ATS_CONNECTORS: dict[str, type[AtsConnector]] = {
    "greenhouse": GreenhouseConnector, "lever": LeverConnector, "ashby": AshbyConnector,
}
