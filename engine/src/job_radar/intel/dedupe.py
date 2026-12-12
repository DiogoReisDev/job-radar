"""Deduplicação: decide se uma vaga coletada já existe (nesta busca ou no histórico).

Níveis, do mais forte ao mais fraco: mesmo id na fonte → mesmo id no ATS → mesma URL canônica
→ fingerprint (empresa|título|cidade) → similaridade (título + descrição + data).
Na dúvida, NÃO junta: duas linhas iguais incomodam menos que uma vaga sumida.

Calibrado com vagas reais em 07/12/2026: a mesma empresa publica vagas quase iguais que são DIFERENTES
("Mobile iOS" × "Mobile Android", "Java" × "C#", a mesma vaga em 10 cidades). Por isso a semelhança exige as
mesmas palavras no título e o mesmo local, e a descrição (modelo da empresa) só confirma.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from rapidfuzz.fuzz import token_set_ratio

from job_radar.db import intel_repo, tracking_repo
from job_radar.db.connection import Database

from .normalize import Normalized, hamming, place_key

TITLE_MIN_RATIO = 90
TITLE_STRICT_RATIO = 97
SIMHASH_MAX_DISTANCE = 6
SIMILAR_WINDOW_DAYS = 30


@dataclass(frozen=True)
class Match:
    opportunity_id: int
    reason: str


def _numbers(title_n: str) -> set[str]:
    return set(re.findall(r"\d+", title_n))


_FILLER = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o", "the", "of", "and", "-", "|", "/"}


def _words(title_n: str) -> set[str]:
    return {w for w in title_n.split() if w not in _FILLER}


def similar(n: Normalized, cand: dict) -> str | None:
    """Motivo se `cand` (linha de opportunities) parece a mesma vaga; None se não houver certeza."""
    if token_set_ratio(n.title_norm, cand["title_norm"]) < TITLE_MIN_RATIO:
        return None
    if _words(n.title_norm) != _words(cand["title_norm"]):
        return None  # uma palavra a mais ou a menos muda a vaga: "iOS" × "Android", "Campinas" × "Jundiaí"
    mine, theirs = place_key(n.place.city, n.location_raw), place_key(cand["city"], cand.get("location_raw") or "")
    if mine and theirs and mine != theirs:
        return None
    if _numbers(n.title_norm) != _numbers(cand["title_norm"]):
        return None  # "Vaga 1" × "Vaga 2", "Analista 2" × "Analista 3"
    if (n.seniority or "") != (cand["seniority"] or ""):
        return None
    if n.place.city and cand["city"] and n.place.city != cand["city"]:
        return None
    if n.simhash is not None and cand["simhash"] is not None:
        if hamming(n.simhash, cand["simhash"]) <= SIMHASH_MAX_DISTANCE:
            return "mesma empresa, título e descrição quase iguais"
        return None
    if token_set_ratio(n.title_norm, cand["title_norm"]) >= TITLE_STRICT_RATIO and n.place.city == cand["city"]:
        return "mesma empresa, mesmo título e mesma cidade (descrição curta demais para comparar)"
    return None


def find_match(db: Database, n: Normalized, current_opportunity_id: int | None) -> Match | None:
    if current_opportunity_id:
        return Match(current_opportunity_id, "mesmo anúncio já visto nesta fonte")
    if n.ats_key and (oid := intel_repo.opportunity_by_ats_key(db, n.ats_key)):
        return Match(oid, "mesmo identificador no sistema de vagas da empresa")
    if n.canonical_url and (oid := intel_repo.opportunity_by_url(db, n.canonical_url)):
        return Match(oid, "mesmo link")
    if n.fingerprint and (oid := intel_repo.opportunity_by_fingerprint(db, n.fingerprint)):
        return Match(oid, "mesma empresa, título e cidade")
    if n.company_norm:
        since = (datetime.now(UTC) - timedelta(days=SIMILAR_WINDOW_DAYS)).isoformat(timespec="seconds")
        for cand in intel_repo.similar_candidates(db, n.company_norm, since):
            reason = similar(n, cand)
            if reason:
                return Match(cand["id"], reason)
    return None


def find_rejection(db: Database, n: Normalized) -> tuple[dict, str] | None:
    """Vaga que o usuário já descartou (ou excluiu pedindo para não ver de novo), mesmo com outro identificador.

    Sem janela de datas: um descarte vale para sempre, até o usuário reconsiderar.
    """
    keys = ([f"ats:{n.ats_key}"] if n.ats_key else []) + ([f"url:{n.canonical_url}"] if n.canonical_url else [])
    if r := tracking_repo.rejection_by_keys(db, keys):
        return r, "mesmo anúncio"
    if r := tracking_repo.rejection_by_fingerprint(db, n.fingerprint):
        return r, "mesma empresa, título e cidade"
    for cand in tracking_repo.rejections_by_company(db, n.company_norm):
        reason = similar(n, cand)
        if reason:
            return cand, reason
    return None
