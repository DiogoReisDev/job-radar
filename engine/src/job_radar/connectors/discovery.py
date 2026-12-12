"""Descoberta e verificação do quadro de vagas (ATS) de cada empresa da tela Empresas.

Descobrir = tentar identificadores prováveis a partir do nome nas APIs públicas do Greenhouse,
Lever e Ashby. Só grava o quadro (com `verified_at`) quando uma consulta real devolve vagas.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable

from job_radar.intel.keywords import fold
from job_radar.net.errors import FetchError, NotFoundError
from job_radar.net.http import HttpClient
from job_radar.settings.models import AppSettings, CompanyOut
from job_radar.settings.service import ConfigService

from .ats import ATS_CONNECTORS, clean_board

log = logging.getLogger(__name__)

_STOP = {"inc", "sa", "s", "a", "ltda", "digital", "solutions", "group", "grupo", "brasil", "brazil", "the", "de",
         "do", "da", "dos", "das", "co", "company", "tecnologia", "technologies", "tech", "bank", "banco"}
MAX_SLUGS = 4


class DiscoveryError(ValueError):
    """Mensagem pronta para o usuário."""


def slug_candidates(company: str) -> list[str]:
    """'XP Inc.' -> ['xpinc', 'xp']; 'CI&T' -> ['ciandt', ...]; 'BTG Pactual' -> ['btgpactual', 'btg-pactual', 'btg']."""
    t = re.sub(r"[^a-z0-9\s]", " ", fold(company).replace("&", " and "))
    tokens = t.split()
    core = [w for w in tokens if w not in _STOP] or tokens
    out: list[str] = []
    for c in ("".join(tokens), "".join(core), "-".join(core), core[0] if core else ""):
        if c and len(c) >= 2 and c not in out:
            out.append(c)
    return out[:MAX_SLUGS]


class BoardDiscovery:
    def __init__(self, config: ConfigService, http_factory: Callable[[AppSettings], HttpClient]):
        self.config = config
        self._http_factory = http_factory

    def _company(self, company_id: int) -> CompanyOut:
        c = next((c for c in self.config.list_companies() if c.id == company_id), None)
        if c is None:
            from job_radar.db.repositories import NotFound

            raise NotFound(f"Empresa {company_id} não encontrada.")
        return c

    async def _probe_ats(self, ats: str, slugs: list[str], http: HttpClient) -> tuple[list[dict], list[str]]:
        conn = ATS_CONNECTORS[ats](lambda: [])
        found: list[dict] = []
        problems: list[str] = []
        for slug in slugs:
            try:
                n = await conn.count(slug, http)
            except NotFoundError:
                continue
            except FetchError as exc:  # bloqueio/robots/fora do ar: registra e para este ATS (sem insistir)
                problems.append(f"{ats}: {exc}")
                break
            found.append({"ats": ats, "board": slug, "jobs": n})
            if n > 0:
                break
        return found, problems

    async def discover(self, company_id: int) -> dict:
        company = self._company(company_id)
        slugs = slug_candidates(company.company)
        async with self._http_factory(self.config.get_settings()) as http:
            results = await asyncio.gather(*(self._probe_ats(ats, slugs, http) for ats in ATS_CONNECTORS))
        found = [f for r in results for f in r[0]]
        problems = [p for r in results for p in r[1]]
        best = max((f for f in found if f["jobs"] > 0), key=lambda f: f["jobs"], default=None)
        # Nome inteiro ("xpinc", "btgpactual") = confiável, grava direto. Só parte do nome ("mercado") pode ser
        # outra empresa: vira sugestão para o usuário confirmar.
        candidate = None
        if best and best["board"] not in slugs[:2]:
            candidate, best = best, None
        if best:
            from job_radar.db import repositories as repo

            repo.company_set_board(self.config.db, company_id, best["ats"], best["board"], verified=True)
            log.info("Quadro descoberto: %s → %s/%s (%s vagas)", company.company, best["ats"], best["board"], best["jobs"])
        return {"company": self._company(company_id), "applied": best, "candidate": candidate, "found": found,
                "tried": slugs,
                "problems": problems}

    async def verify(self, company_id: int) -> dict:
        company = self._company(company_id)
        if company.ats not in ATS_CONNECTORS:
            raise DiscoveryError("Só dá para verificar quadros Greenhouse, Lever ou Ashby por enquanto.")
        board = clean_board(company.board)
        if not board:
            raise DiscoveryError("Informe o identificador do quadro (ou use Descobrir).")
        conn = ATS_CONNECTORS[company.ats](lambda: [])
        async with self._http_factory(self.config.get_settings()) as http:
            try:
                n = await conn.count(board, http)
            except NotFoundError:
                raise DiscoveryError(f"O quadro “{board}” não existe no {company.ats.title()}.") from None
            except FetchError as exc:
                raise DiscoveryError(str(exc)) from None
        from job_radar.db import repositories as repo

        repo.company_set_board(self.config.db, company_id, company.ats, board, verified=True)
        return {"company": self._company(company_id), "jobs": n}
