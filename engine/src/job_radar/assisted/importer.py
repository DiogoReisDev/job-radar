"""Importar uma vaga que o usuário achou (modo assistido).

O usuário cola o link e o texto do anúncio. O app NÃO abre o link quando ele é de uma plataforma em modo
assistido (LinkedIn, Indeed, Gupy…): usa só o que foi colado. Se a empresa está na lista com um quadro
Greenhouse/Lever/Ashby, procura a mesma vaga na API oficial; achando, a versão oficial vira o link principal e
confirma que a vaga está aberta.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from job_radar.connectors.base import RawPosting
from job_radar.db import intel_repo
from job_radar.intel.dedupe import _numbers, _words
from job_radar.intel.keywords import fold
from job_radar.intel.liveness import NOT_CHECKED, PENDING
from job_radar.intel.normalize import canonical_url, company_norm, normalize, place_key
from job_radar.net.errors import FetchError

if TYPE_CHECKING:
    from job_radar.intel.service import IntelService
    from job_radar.pipeline.engine import SearchEngine
    from job_radar.settings.service import ConfigService

log = logging.getLogger(__name__)

MANUAL_SOURCE = "manual"
API_ATS = ("greenhouse", "lever", "ashby")
# Domínio → fonte. A ordem importa: o primeiro sufixo que casar vence.
HOSTS: list[tuple[str, str]] = [
    ("linkedin.com", "linkedin"), ("indeed.com", "indeed"), ("gupy.io", "gupy"), ("vagas.com.br", "vagas_com"),
    ("catho.com.br", "catho"), ("infojobs.com.br", "infojobs"), ("geekhunter.com", "geekhunter"),
    ("geekhunter.com.br", "geekhunter"), ("remotar.com.br", "remotar"), ("programathor.com.br", "programathor"),
    ("trampos.co", "trampos"), ("coodesh.com", "coodesh"), ("greenhouse.io", "greenhouse"), ("lever.co", "lever"),
    ("ashbyhq.com", "ashby"), ("github.com", "github_vagas"), ("nube.com.br", "nube"),
    ("himalayas.app", "himalayas"), ("ciee.org.br", "ciee"),
    ("ciee.app", "ciee"), ("ciadeestagios.com.br", "cia_estagios"),
]
_KIND = {"greenhouse": "ats", "lever": "ats", "ashby": "ats", "github_vagas": "community", MANUAL_SOURCE: "company",
         "programathor": "board", "nube": "board", "ciee": "board",
         "himalayas": "board"}


class ImportError_(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ImportIn(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    title: str = Field(min_length=2, max_length=300)
    company: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=60000)

    @field_validator("url")
    @classmethod
    def _http(cls, v: str) -> str:
        v = v.strip()
        if urlsplit(v).scheme not in ("http", "https") or not urlsplit(v).netloc:
            raise ValueError("Cole o link completo do anúncio (começando com https://).")
        return v

    @field_validator("title", "company", "location")
    @classmethod
    def _strip(cls, v: str) -> str:
        return re.sub(r"\s+", " ", v).strip()


@dataclass
class Official:
    found: bool
    message: str
    source_id: str | None = None
    url: str | None = None
    posting: RawPosting | None = None


def detect_source(url: str) -> str:
    host = urlsplit(url).netloc.lower().split(":")[0]
    for suffix, sid in HOSTS:
        if host == suffix or host.endswith("." + suffix):
            return sid
    return MANUAL_SOURCE


def same_job(imported, official) -> bool:
    """Mesmas palavras no título, mesmos números e local compatível (o texto colado e o oficial podem diferir)."""
    if _words(imported.title_norm) != _words(official.title_norm):
        return False
    if _numbers(imported.title_norm) != _numbers(official.title_norm):
        return False
    a = place_key(imported.place.city, imported.location_raw)
    b = place_key(official.place.city, official.location_raw)
    return not (a and b and a != b)


def _row(source_job_id: str, url: str, title: str, company: str, location: str, description: str,
         raw: dict, posted_at: str | None = None, apply_url: str | None = None) -> dict:
    return {"source_job_id": source_job_id, "url": url, "apply_url": apply_url, "title": title, "company": company,
            "location": location, "description": description, "posted_at": posted_at,
            "raw": json.dumps(raw, ensure_ascii=False), "is_test": 0}


class ImportService:
    def __init__(self, config: ConfigService, intel: IntelService, engine: SearchEngine):
        self.config = config
        self.intel = intel
        self.engine = engine
        self.db = intel.db

    def _source(self, sid: str):
        return next((s for s in self.config.list_sources() if s.id == sid), None)

    def import_job(self, data: ImportIn) -> dict:
        sid = detect_source(data.url)
        src = self._source(sid)
        assisted = src is not None and src.mode == "assisted"
        name = src.name if src else "site da empresa"
        canon = canonical_url(data.url) or data.url
        posting_id = intel_repo.upsert_posting(self.db, sid, _row(
            "import:" + hashlib.sha1(canon.encode()).hexdigest()[:20], data.url, data.title, data.company,
            data.location, data.description, {"imported": True}))
        n = normalize(title=data.title, company=data.company, location=data.location, description=data.description,
                      url=data.url)

        official = self._find_official(data, n)
        if official.posting is not None:
            off_opp = self._ingest_official(official)
            if off_opp:
                intel_repo.prelink_posting(self.db, posting_id, off_opp)
        opp_id, _job = self.intel.ingest_one(posting_id, sid, _KIND.get(sid, "platform"), source_name=name)
        if opp_id is None:
            raise ImportError_("Não foi possível analisar a vaga importada.")
        opp = intel_repo.get_opportunity(self.db, opp_id)
        if opp and opp["best_source_id"] == sid and opp["activity_state"] in (PENDING, NOT_CHECKED):
            if assisted:
                self.intel.mark_not_checked(opp_id, [
                    f"Importada por você. O app não acessa {name} (modo assistido): abra o link para conferir "
                    "se ainda está aberta."])
            else:
                try:  # API oficial (Greenhouse/Lever/Ashby/GitHub) ou página da empresa (com robots.txt)
                    self.engine.revalidate(opp_id)
                except Exception as exc:  # noqa: BLE001 - a vaga já foi importada; só a conferência falhou
                    log.info("Conferência da vaga importada falhou: %s", type(exc).__name__)
                    self.intel.mark_not_checked(opp_id, ["Não foi possível conferir agora. Use “Revalidar”."])
        log.info("Vaga importada de %s (oportunidade %s, oficial: %s)", sid, opp_id, official.found)
        return {"opportunity_id": opp_id, "source_id": sid, "source_name": name, "assisted": assisted,
                "official": {"found": official.found, "message": official.message, "source_id": official.source_id,
                             "url": official.url}}

    # ------------------------------------------------------------------ versão oficial
    def _find_official(self, data: ImportIn, n) -> Official:
        if detect_source(data.url) in API_ATS:
            return Official(False, "O link colado já é do sistema de vagas oficial da empresa.")
        if not data.company:
            return Official(False, "Informe a empresa para o app procurar a versão oficial da vaga.")
        target = company_norm(data.company)
        companies = [c for c in self.config.list_companies()
                     if c.ats in API_ATS and c.board and (company_norm(c.company) == target
                                                          or fold(c.board) == fold(data.company).replace(" ", ""))]
        if not companies:
            return Official(False, f"{data.company} não está na lista de empresas com quadro Greenhouse, Lever ou "
                                   "Ashby; não há versão oficial para procurar.")
        c = companies[0]
        try:
            postings = self.engine.fetch_board(c.ats, c.company, c.board)
        except FetchError as exc:
            return Official(False, f"Não consegui consultar o quadro oficial de {c.company.rstrip('.')}: {exc.message}")
        for p in postings:
            cand = normalize(title=p.title, company=p.company, location=p.location, description=p.description,
                             url=p.url)
            if same_job(n, cand):
                return Official(True, f"Versão oficial encontrada no quadro de {c.company.rstrip('.')}.", c.ats, p.url, p)
        return Official(False, f"Não achei uma vaga com o mesmo título no quadro oficial de {c.company.rstrip('.')} "
                               f"({len(postings)} vagas no Brasil consultadas).")

    def _ingest_official(self, official: Official) -> int | None:
        ats, posting = official.source_id or "", official.posting
        assert posting is not None
        pid = intel_repo.upsert_posting(self.db, ats, _row(
            posting.source_job_id, posting.url, posting.title, posting.company, posting.location,
            posting.description, posting.raw, posting.posted_at, posting.apply_url))
        src = self._source(ats)
        opp_id, _job = self.intel.ingest_one(pid, ats, "ats", source_name=src.name if src else ats, confirms=True)
        return opp_id
