"""SQL da inteligência de vagas: oportunidades (permanente), vínculos, cache de validação e cache HTTP."""

from __future__ import annotations

import json
import sqlite3
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any

from .connection import Database, now_iso

JSON_FIELDS = ("requirements", "activity_evidence", "fit_details", "reliability_details")


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_FIELDS:
        if k in d and isinstance(d[k], str):
            d[k] = json.loads(d[k] or "{}")
    return d


# ---------- deduplicação ----------

def opportunity_by_ats_key(db: Database, key: str) -> int | None:
    with db.read() as c:
        r = c.execute("SELECT opportunity_id FROM postings WHERE ats_key = ? AND opportunity_id IS NOT NULL LIMIT 1",
                      (key,)).fetchone()
    return r[0] if r else None


def opportunity_by_url(db: Database, url: str) -> int | None:
    with db.read() as c:
        r = c.execute("SELECT opportunity_id FROM postings WHERE canonical_url = ? AND opportunity_id IS NOT NULL LIMIT 1",
                      (url,)).fetchone()
    return r[0] if r else None


def opportunity_by_fingerprint(db: Database, fp: str) -> int | None:
    with db.read() as c:
        r = c.execute("SELECT id FROM opportunities WHERE fingerprint = ? ORDER BY id LIMIT 1", (fp,)).fetchone()
    return r[0] if r else None


def similar_candidates(db: Database, company_norm: str, since_iso: str) -> list[dict]:
    with db.read() as c:
        return [dict(r) for r in c.execute(
            "SELECT id, title_norm, simhash, city, seniority, location_raw FROM opportunities "
            "WHERE company_norm = ? AND first_found_at >= ? ORDER BY id DESC LIMIT 200", (company_norm, since_iso))]


# ---------- postings ----------

def unlinked_run_postings(db: Database, run_id: int) -> list[dict]:
    with db.read() as c:
        return [dict(r) for r in c.execute(
            "SELECT p.*, rp.source_id AS run_source_id FROM run_postings rp JOIN postings p ON p.id = rp.posting_id "
            "WHERE rp.run_id = ? AND NOT EXISTS (SELECT 1 FROM run_opportunities ro WHERE ro.run_id = rp.run_id "
            "AND ro.opportunity_id = p.opportunity_id)", (run_id,))]


def postings_by_ids(db: Database, ids: list[int]) -> list[dict]:
    if not ids:
        return []
    with db.read() as c:
        marks = ",".join("?" * len(ids))
        return [dict(r) for r in c.execute(f"SELECT * FROM postings WHERE id IN ({marks}) ORDER BY id", ids)]


def opportunity_sources(db: Database, opp_id: int) -> list[dict]:
    with db.read() as c:
        return [dict(r) for r in c.execute(
            "SELECT source_id, source_kind, url, apply_url, first_seen_at, last_seen_at FROM postings "
            "WHERE opportunity_id = ? ORDER BY id", (opp_id,))]


# ---------- oportunidades ----------

OPP_COLUMNS = ("title", "company", "company_norm", "title_norm", "fingerprint", "description", "description_hash",
               "simhash", "location_raw", "city", "state", "modality", "remote_abroad", "seniority", "contract",
               "years_required", "salary_min", "salary_max", "category", "requirements", "posted_at", "best_url",
               "best_source_id", "official_apply_url", "is_test")


def _encode(values: dict[str, Any]) -> dict[str, Any]:
    return {k: json.dumps(v, ensure_ascii=False) if k in JSON_FIELDS and not isinstance(v, str) else v
            for k, v in values.items()}


FTS_FIELDS = ("title", "company", "description")


def _index_text(c: sqlite3.Connection, opp_id: int) -> None:
    """Mantém a busca por texto (opportunities_fts) igual à oportunidade."""
    row = c.execute("SELECT title, company, description FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
    if row is not None:
        c.execute("INSERT OR REPLACE INTO opportunities_fts(rowid, title, company, description) VALUES (?, ?, ?, ?)",
                  (opp_id, row[0], row[1], row[2]))


def insert_opportunity(db: Database, values: dict[str, Any]) -> int:
    ts = now_iso()
    v = _encode({**values, "first_found_at": ts, "updated_at": ts})
    cols = [k for k in v if k in (*OPP_COLUMNS, "first_found_at", "updated_at")]
    with db.tx() as c:
        oid = int(c.execute(f"INSERT INTO opportunities({', '.join(cols)}) VALUES ({', '.join(':' + k for k in cols)})",
                            v).lastrowid)
        _index_text(c, oid)
        return oid


def update_opportunity(db: Database, opp_id: int, values: dict[str, Any]) -> None:
    if not values:
        return
    v = _encode({**values, "updated_at": now_iso()})
    sets = ", ".join(f"{k} = :{k}" for k in v)
    with db.tx() as c:
        c.execute(f"UPDATE opportunities SET {sets} WHERE id = :_id", {**v, "_id": opp_id})
        if any(k in values for k in FTS_FIELDS):
            _index_text(c, opp_id)


def rebuild_text_index_if_needed(db: Database) -> int:
    """Oportunidades criadas antes da busca por texto existir (migração 0004) entram no índice."""
    with db.tx() as c:
        n_opp = c.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0]
        n_fts = c.execute("SELECT COUNT(*) FROM opportunities_fts").fetchone()[0]
        if n_opp == n_fts:
            return 0
        c.execute("DELETE FROM opportunities_fts")
        c.execute("INSERT INTO opportunities_fts(rowid, title, company, description) "
                  "SELECT id, title, company, description FROM opportunities")
        return n_opp


def get_opportunity(db: Database, opp_id: int) -> dict | None:
    with db.read() as c:
        return _row(c.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,)).fetchone())


def link_posting(db: Database, posting_id: int, opp_id: int, canonical: str, ats: str | None, kind: str) -> None:
    with db.tx() as c:
        c.execute("UPDATE postings SET opportunity_id = ?, canonical_url = ?, ats_key = ?, source_kind = ? WHERE id = ?",
                  (opp_id, canonical, ats, kind, posting_id))


def upsert_posting(db: Database, source_id: str, p: dict[str, Any]) -> int:
    """Grava (ou atualiza) uma vaga fora de uma busca — importação manual. Mesmo formato de `_posting_row`."""
    ts = now_iso()
    with db.tx() as c:
        c.execute(
            "INSERT INTO postings(source_id, source_job_id, url, apply_url, title, company, location_raw, "
            "description, posted_at, raw, is_test, first_seen_at, last_seen_at) "
            "VALUES (:source_id, :source_job_id, :url, :apply_url, :title, :company, :location, :description, "
            ":posted_at, :raw, :is_test, :ts, :ts) "
            "ON CONFLICT(source_id, source_job_id) DO UPDATE SET url = excluded.url, apply_url = excluded.apply_url, "
            "title = excluded.title, company = excluded.company, location_raw = excluded.location_raw, "
            "description = excluded.description, posted_at = COALESCE(excluded.posted_at, posted_at), "
            "raw = excluded.raw, last_seen_at = excluded.last_seen_at",
            {**p, "source_id": source_id, "ts": ts},
        )
        return c.execute("SELECT id FROM postings WHERE source_id = ? AND source_job_id = ?",
                         (source_id, p["source_job_id"])).fetchone()[0]


def prelink_posting(db: Database, posting_id: int, opp_id: int) -> None:
    """Liga a vaga a uma oportunidade antes da análise (a deduplicação então junta nela)."""
    with db.tx() as c:
        c.execute("UPDATE postings SET opportunity_id = ? WHERE id = ? AND opportunity_id IS NULL", (opp_id, posting_id))


def add_to_run(db: Database, run_id: int, opp_id: int, source_id: str) -> bool:
    with db.tx() as c:
        return c.execute(
            "INSERT OR IGNORE INTO run_opportunities(run_id, opportunity_id, source_id, added_at) VALUES (?, ?, ?, ?)",
            (run_id, opp_id, source_id, now_iso())).rowcount > 0


def run_opportunities(db: Database, run_id: int) -> list[dict]:
    with db.read() as c:
        rows = c.execute(
            "SELECT o.*, ro.source_id AS run_source_id, "
            "(SELECT GROUP_CONCAT(DISTINCT p.source_id) FROM postings p WHERE p.opportunity_id = o.id) AS all_sources, "
            "t.status AS tracking_status, t.applied_at, t.updated_at AS tracking_updated_at "
            "FROM run_opportunities ro JOIN opportunities o ON o.id = ro.opportunity_id "
            "LEFT JOIN tracking t ON t.opportunity_id = o.id WHERE ro.run_id = ?",
            (run_id,)).fetchall()
    return [_row(r) for r in rows]  # type: ignore[misc]


def run_source_stats(db: Database, run_id: int, min_fit: int, include_test: bool) -> dict[str, dict[str, int]]:
    """Por fonte da execução: vagas únicas, validadas, aprovadas (podem ir à lista principal) e descartadas."""
    with db.read() as c:
        rows = c.execute(
            "SELECT ro.source_id, COUNT(*) AS unique_count, "
            "SUM(o.activity_state NOT IN ('pendente', 'nao_verificada')) AS validated, "
            "SUM(o.fit_blocked = 0 AND COALESCE(o.fit_score, 0) >= ? "
            "    AND o.activity_state NOT IN ('expirada', 'link_invalido') "
            "    AND COALESCE(t.status, 'enviar') = 'enviar') AS approved, "
            "SUM(o.activity_state IN ('expirada', 'link_invalido')) AS discarded "
            "FROM run_opportunities ro JOIN opportunities o ON o.id = ro.opportunity_id "
            "LEFT JOIN tracking t ON t.opportunity_id = o.id "
            "WHERE ro.run_id = ? AND (? OR o.is_test = 0) GROUP BY ro.source_id",
            (min_fit, run_id, int(include_test))).fetchall()
    return {r["source_id"]: {"unique": r["unique_count"], "validated": r["validated"] or 0,
                             "approved": r["approved"] or 0, "discarded": r["discarded"] or 0} for r in rows}


def opportunities_in_run_or_recent(db: Database, run_id: int | None) -> list[int]:
    with db.read() as c:
        if run_id is None:
            return [r[0] for r in c.execute("SELECT id FROM opportunities")]
        return [r[0] for r in c.execute("SELECT opportunity_id FROM run_opportunities WHERE run_id = ?", (run_id,))]


# ---------- cache de validação ----------

def cached_validation(db: Database, url: str) -> dict | None:
    with db.read() as c:
        r = c.execute("SELECT * FROM validations WHERE url = ? AND expires_at > ?", (url, now_iso())).fetchone()
    if r is None:
        return None
    return {"state": r["state"], "evidence": json.loads(r["evidence"]), "checked_at": r["checked_at"]}


def store_validation(db: Database, url: str, state: str, evidence: list[str], ttl_hours: int) -> str:
    ts = datetime.now(UTC).replace(microsecond=0)
    with db.tx() as c:
        c.execute(
            "INSERT INTO validations(url, state, evidence, checked_at, expires_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(url) DO UPDATE SET state = excluded.state, evidence = excluded.evidence, "
            "checked_at = excluded.checked_at, expires_at = excluded.expires_at",
            (url, state, json.dumps(evidence, ensure_ascii=False), ts.isoformat(),
             (ts + timedelta(hours=ttl_hours)).isoformat()))
    return ts.isoformat()


def forget_validation(db: Database, url: str) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM validations WHERE url = ?", (url,))


# ---------- cache HTTP ----------

MAX_BODY = 2 * 1024 * 1024
HTTP_CACHE_DAYS = 7


class SqliteHttpCache:
    """Guarda ETag/Last-Modified e o corpo da última resposta para requisições condicionais."""

    def __init__(self, db: Database):
        self.db = db

    def lookup(self, url: str) -> dict | None:
        with self.db.read() as c:
            r = c.execute("SELECT etag, last_modified, headers, body FROM http_cache WHERE url = ?", (url,)).fetchone()
        if r is None:
            return None
        return {"etag": r["etag"], "last_modified": r["last_modified"], "headers": json.loads(r["headers"]),
                "body": zlib.decompress(r["body"])}

    def store(self, url: str, etag: str | None, last_modified: str | None, headers: dict, body: bytes) -> None:
        if not (etag or last_modified) or len(body) > MAX_BODY:
            return
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO http_cache(url, etag, last_modified, headers, body, fetched_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(url) DO UPDATE SET etag = excluded.etag, last_modified = excluded.last_modified, "
                "headers = excluded.headers, body = excluded.body, fetched_at = excluded.fetched_at",
                (url, etag, last_modified, json.dumps(headers), zlib.compress(body, 6), now_iso()))

    def prune(self) -> int:
        cutoff = (datetime.now(UTC) - timedelta(days=HTTP_CACHE_DAYS)).isoformat(timespec="seconds")
        with self.db.tx() as c:
            n = c.execute("DELETE FROM http_cache WHERE fetched_at < ?", (cutoff,)).rowcount
            n += c.execute("DELETE FROM validations WHERE expires_at < ?", (now_iso(),)).rowcount
        return n
