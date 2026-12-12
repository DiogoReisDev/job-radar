"""Avisos (sininho). Único lugar com SQL de notifications/notified_opportunities."""

from __future__ import annotations

import json

from .connection import Database, now_iso


def candidates(db: Database, run_id: int, min_fit: int, include_test: bool) -> list[dict]:
    """Vagas desta busca que podem virar aviso: boas, abertas, ainda não tratadas e nunca avisadas."""
    with db.read() as c:
        rows = c.execute(
            "SELECT o.id, o.title, o.company, o.company_norm, o.fit_score, o.category "
            "FROM run_opportunities ro JOIN opportunities o ON o.id = ro.opportunity_id "
            "LEFT JOIN tracking t ON t.opportunity_id = o.id "
            "LEFT JOIN notified_opportunities n ON n.opportunity_id = o.id "
            "WHERE ro.run_id = ? AND n.opportunity_id IS NULL AND o.fit_blocked = 0 "
            "AND COALESCE(o.fit_score, 0) >= ? AND o.activity_state NOT IN ('expirada', 'link_invalido') "
            "AND COALESCE(t.status, 'nova') IN ('nova', 'enviar') AND (? OR o.is_test = 0) "
            "ORDER BY o.fit_score DESC",
            (run_id, min_fit, int(include_test))).fetchall()
    return [dict(r) for r in rows]


def add(db: Database, company: str, title: str, body: str, opportunity_ids: list[int]) -> int:
    now = now_iso()
    with db.tx() as c:
        nid = c.execute(
            "INSERT INTO notifications(created_at, company, title, body, opportunity_ids) VALUES (?, ?, ?, ?, ?)",
            (now, company, title, body, json.dumps(opportunity_ids))).lastrowid
        c.executemany("INSERT OR IGNORE INTO notified_opportunities(opportunity_id, notified_at) VALUES (?, ?)",
                      [(oid, now) for oid in opportunity_ids])
    return int(nid)


def list_recent(db: Database, limit: int = 50) -> list[dict]:
    with db.read() as c:
        rows = c.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "opportunity_ids": json.loads(r["opportunity_ids"])} for r in rows]


def unread_count(db: Database) -> int:
    with db.read() as c:
        return int(c.execute("SELECT COUNT(*) FROM notifications WHERE read_at IS NULL").fetchone()[0])


def mark_read(db: Database, ids: list[int] | None) -> int:
    """ids=None marca todos."""
    with db.tx() as c:
        if ids is None:
            return c.execute("UPDATE notifications SET read_at = ? WHERE read_at IS NULL", (now_iso(),)).rowcount
        marks = ",".join("?" * len(ids)) or "NULL"
        return c.execute(f"UPDATE notifications SET read_at = ? WHERE read_at IS NULL AND id IN ({marks})",
                         (now_iso(), *ids)).rowcount


def delete_read(db: Database) -> int:
    with db.tx() as c:
        return c.execute("DELETE FROM notifications WHERE read_at IS NOT NULL").rowcount
