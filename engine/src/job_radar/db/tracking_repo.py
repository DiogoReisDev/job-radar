"""SQL da gestão de candidaturas: acompanhamento, histórico de status, bloqueios e busca no histórico.

Nada aqui é apagado por "Limpar execução". `notes` e `followup_url` chegam já cifrados (bytes).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .connection import Database, now_iso

STATUSES = ("enviar", "enviada", "sem_interesse", "arquivada")
NEW = "nova"  # sem linha em tracking


def get_tracking(db: Database, opp_id: int) -> dict | None:
    with db.read() as c:
        r = c.execute("SELECT * FROM tracking WHERE opportunity_id = ?", (opp_id,)).fetchone()
    return dict(r) if r else None


def history(db: Database, opp_id: int) -> list[dict]:
    with db.read() as c:
        return [dict(r) for r in c.execute(
            "SELECT from_status, to_status, at, note FROM status_history WHERE opportunity_id = ? ORDER BY at, id",
            (opp_id,))]


def set_status(db: Database, opp_id: int, status: str, *, applied_at: str | None = None,
               applied_via_source: str | None = None, original_url: str | None = None,
               followup_url: bytes | None = None, notes: bytes | None = None, note: str = "") -> None:
    """Muda o status (ou remove, com status='nova') e registra no histórico com data e hora — numa transação.

    Campos None mantêm o valor anterior; para apagar um campo, mande bytes/str vazios.
    """
    ts = now_iso()
    with db.tx() as c:
        cur = c.execute("SELECT * FROM tracking WHERE opportunity_id = ?", (opp_id,)).fetchone()
        old = cur["status"] if cur else NEW
        if status == NEW:
            c.execute("DELETE FROM tracking WHERE opportunity_id = ?", (opp_id,))
        elif cur is None:
            c.execute(
                "INSERT INTO tracking(opportunity_id, status, applied_at, applied_via_source, original_url, followup_url, "
                "notes, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (opp_id, status, applied_at, applied_via_source, original_url, followup_url, notes, ts, ts))
        else:
            def keep(new: Any, prev: Any) -> Any:
                return prev if new is None else new

            c.execute(
                "UPDATE tracking SET status = ?, applied_at = ?, applied_via_source = ?, original_url = ?, "
                "followup_url = ?, notes = ?, updated_at = ? WHERE opportunity_id = ?",
                (status, keep(applied_at, cur["applied_at"]), keep(applied_via_source, cur["applied_via_source"]),
                 keep(original_url, cur["original_url"]), keep(followup_url, cur["followup_url"]),
                 keep(notes, cur["notes"]), ts, opp_id))
        if old != status:
            c.execute("INSERT INTO status_history(opportunity_id, from_status, to_status, at, note) VALUES (?, ?, ?, ?, ?)",
                      (opp_id, old, status, ts, note))


def statuses_for(db: Database, opp_ids: list[int]) -> dict[int, dict]:
    if not opp_ids:
        return {}
    with db.read() as c:
        marks = ",".join("?" * len(opp_ids))
        return {r["opportunity_id"]: dict(r) for r in c.execute(
            f"SELECT opportunity_id, status, applied_at, updated_at FROM tracking WHERE opportunity_id IN ({marks})",
            opp_ids)}


# ---------------------------------------------------------------- contadores

def counters(db: Database, include_test: bool) -> dict[str, int]:
    with db.read() as c:
        rows = c.execute(
            "SELECT COALESCE(t.status, 'nova') AS s, COUNT(*) FROM opportunities o "
            "LEFT JOIN tracking t ON t.opportunity_id = o.id WHERE (? OR o.is_test = 0) GROUP BY s",
            (int(include_test),)).fetchall()
    out = {s: 0 for s in (NEW, *STATUSES)}
    out.update({r[0]: r[1] for r in rows})
    out["total"] = sum(out[s] for s in (NEW, *STATUSES))
    return out


def applied_by_source(db: Database, include_test: bool) -> list[dict]:
    with db.read() as c:
        return [dict(r) for r in c.execute(
            "SELECT COALESCE(t.applied_via_source, o.best_source_id) AS source_id, COUNT(*) AS total "
            "FROM tracking t JOIN opportunities o ON o.id = t.opportunity_id "
            "WHERE t.status = 'enviada' AND (? OR o.is_test = 0) GROUP BY 1 ORDER BY total DESC, source_id",
            (int(include_test),))]


def filter_options(db: Database, include_test: bool) -> dict[str, list[str]]:
    with db.read() as c:
        sources = [r[0] for r in c.execute(
            "SELECT DISTINCT p.source_id FROM postings p JOIN opportunities o ON o.id = p.opportunity_id "
            "WHERE (? OR o.is_test = 0) ORDER BY 1", (int(include_test),))]
        cats = [r[0] for r in c.execute(
            "SELECT DISTINCT category FROM opportunities WHERE category IS NOT NULL AND (? OR is_test = 0) ORDER BY 1",
            (int(include_test),))]
    return {"sources": sources, "categories": cats}


# ---------------------------------------------------------------- busca no histórico

@dataclass
class Filters:
    status: str | None = None          # None = todas; 'nova' = sem acompanhamento
    source: str | None = None
    category: str | None = None
    company: str = ""
    title: str = ""
    q: str = ""
    date_from: str | None = None       # AAAA-MM-DD (data da candidatura, ou da descoberta se não houver)
    date_to: str | None = None
    include_test: bool = False


def _fts_terms(text: str, column: str | None = None) -> list[str]:
    words = re.findall(r"\w+", text or "", flags=re.UNICODE)
    prefix = f"{column} : " if column else ""
    return [f'{prefix}"{w}"*' for w in words]


def fts_query(f: Filters) -> str:
    """Busca sem acento, por prefixo, todas as palavras (E)."""
    return " AND ".join(_fts_terms(f.q) + _fts_terms(f.company, "company") + _fts_terms(f.title, "title"))


def search(db: Database, f: Filters, limit: int, offset: int) -> tuple[list[dict], int]:
    where = ["(? OR o.is_test = 0)"]
    args: list[Any] = [int(f.include_test)]
    if f.status == NEW:
        where.append("t.status IS NULL")
    elif f.status:
        where.append("t.status = ?")
        args.append(f.status)
    if f.source:
        where.append("(t.applied_via_source = ? OR EXISTS (SELECT 1 FROM postings p WHERE p.opportunity_id = o.id "
                     "AND p.source_id = ?))")
        args += [f.source, f.source]
    if f.category:
        where.append("o.category = ?")
        args.append(f.category)
    match = fts_query(f)
    if match:
        where.append("o.id IN (SELECT rowid FROM opportunities_fts WHERE opportunities_fts MATCH ?)")
        args.append(match)
    ref = "COALESCE(t.applied_at, o.first_found_at)"
    if f.date_from:
        where.append(f"substr({ref}, 1, 10) >= ?")
        args.append(f.date_from)
    if f.date_to:
        where.append(f"substr({ref}, 1, 10) <= ?")
        args.append(f.date_to)
    base = f"FROM opportunities o LEFT JOIN tracking t ON t.opportunity_id = o.id WHERE {' AND '.join(where)}"
    with db.read() as c:
        total = c.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
        rows = c.execute(
            "SELECT o.id, o.title, o.company, o.city, o.modality, o.category, o.seniority, o.best_source_id, o.best_url, "
            "o.fit_score, o.reliability_score, o.activity_state, o.first_found_at, o.posted_at, o.is_test, "
            "t.status AS tracking_status, t.applied_at, t.applied_via_source, t.updated_at AS tracking_updated_at, "
            f"{ref} AS ref_date {base} ORDER BY ref_date DESC, o.id DESC LIMIT ? OFFSET ?",
            [*args, limit, offset]).fetchall()
    return [dict(r) for r in rows], int(total)


# ---------------------------------------------------------------- bloqueios ("não mostrar de novo")

def add_rejection(db: Database, opp: dict, keys: list[str]) -> int:
    with db.tx() as c:
        rid = int(c.execute(
            "INSERT INTO rejection_fingerprints(opportunity_id, title, company, fingerprint, company_norm, title_norm, "
            "simhash, city, seniority, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (opp["id"], opp["title"], opp["company"], opp["fingerprint"], opp["company_norm"], opp["title_norm"],
             opp["simhash"], opp["city"], opp["seniority"], now_iso())).lastrowid)
        c.executemany("INSERT OR IGNORE INTO rejection_keys(rejection_id, key) VALUES (?, ?)",
                      [(rid, k) for k in sorted(set(keys)) if k])
    return rid


def has_rejection(db: Database, opp_id: int) -> bool:
    with db.read() as c:
        row = c.execute("SELECT 1 FROM rejection_fingerprints WHERE opportunity_id = ? LIMIT 1", (opp_id,)).fetchone()
    return row is not None


def remove_rejections(db: Database, opp_id: int) -> int:
    with db.tx() as c:
        return c.execute("DELETE FROM rejection_fingerprints WHERE opportunity_id = ?", (opp_id,)).rowcount


def rejection_by_keys(db: Database, keys: list[str]) -> dict | None:
    keys = [k for k in keys if k]
    if not keys:
        return None
    with db.read() as c:
        marks = ",".join("?" * len(keys))
        r = c.execute(f"SELECT r.* FROM rejection_keys k JOIN rejection_fingerprints r ON r.id = k.rejection_id "
                      f"WHERE k.key IN ({marks}) ORDER BY r.id LIMIT 1", keys).fetchone()
    return dict(r) if r else None


def rejection_by_fingerprint(db: Database, fp: str) -> dict | None:
    if not fp:
        return None
    with db.read() as c:
        r = c.execute("SELECT * FROM rejection_fingerprints WHERE fingerprint = ? ORDER BY id LIMIT 1", (fp,)).fetchone()
    return dict(r) if r else None


def rejections_by_company(db: Database, company_norm: str) -> list[dict]:
    if not company_norm:
        return []
    with db.read() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM rejection_fingerprints WHERE company_norm = ? ORDER BY id DESC LIMIT 200", (company_norm,))]


def adopt_rejection(db: Database, rejection_id: int, opp_id: int) -> None:
    """Bloqueio de vaga excluída passa a pertencer à republicação (reconsiderar a nova libera o bloqueio)."""
    with db.tx() as c:
        c.execute("UPDATE rejection_fingerprints SET opportunity_id = ? WHERE id = ? AND opportunity_id IS NULL",
                  (opp_id, rejection_id))


def orphan_rejections(db: Database) -> int:
    with db.read() as c:
        return int(c.execute("SELECT COUNT(*) FROM rejection_fingerprints WHERE opportunity_id IS NULL").fetchone()[0])


def clear_orphan_rejections(db: Database) -> int:
    with db.tx() as c:
        return c.execute("DELETE FROM rejection_fingerprints WHERE opportunity_id IS NULL").rowcount


def posting_keys(db: Database, opp_id: int) -> list[str]:
    """Identidades das aparições da vaga (ATS e URL canônica), para reconhecer republicações."""
    with db.read() as c:
        rows = c.execute("SELECT ats_key, canonical_url FROM postings WHERE opportunity_id = ?", (opp_id,)).fetchall()
    return [f"ats:{r[0]}" for r in rows if r[0]] + [f"url:{r[1]}" for r in rows if r[1]]


# ---------------------------------------------------------------- exclusão

def existing_ids(db: Database, ids: list[int]) -> list[int]:
    if not ids:
        return []
    with db.read() as c:
        marks = ",".join("?" * len(ids))
        return [r[0] for r in c.execute(f"SELECT id FROM opportunities WHERE id IN ({marks})", ids)]


def delete_opportunities(db: Database, ids: list[int]) -> int:
    """Apaga oportunidade + acompanhamento + histórico + aparições. Bloqueios já gravados continuam valendo."""
    if not ids:
        return 0
    with db.tx() as c:
        marks = ",".join("?" * len(ids))
        c.execute(f"DELETE FROM postings WHERE opportunity_id IN ({marks})", ids)
        n = c.execute(f"DELETE FROM opportunities WHERE id IN ({marks})", ids).rowcount
        c.executemany("DELETE FROM opportunities_fts WHERE rowid = ?", [(i,) for i in ids])
    return n
