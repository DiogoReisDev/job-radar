"""Marcas do modo assistido e do modo captura. Único lugar com SQL de assisted_opened/capture_ignored."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from .connection import Database, now_iso

OPENED_DAYS = 7


def mark_opened(db: Database, link_key: str) -> str:
    now = now_iso()
    with db.tx() as c:
        c.execute("INSERT INTO assisted_opened(link_key, opened_at) VALUES (?, ?) "
                  "ON CONFLICT(link_key) DO UPDATE SET opened_at = excluded.opened_at", (link_key, now))
    return now


def opened_recent(db: Database, days: int = OPENED_DAYS) -> dict[str, str]:
    """{link_key: opened_at} dos últimos `days` dias; apaga as marcas mais antigas."""
    limit = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    with db.tx() as c:
        c.execute("DELETE FROM assisted_opened WHERE opened_at < ?", (limit,))
        rows = c.execute("SELECT link_key, opened_at FROM assisted_opened").fetchall()
    return {r["link_key"]: r["opened_at"] for r in rows}


def add_ignored(db: Database, title: str, company: str, fingerprint: str, canonical_url: str) -> None:
    with db.tx() as c:
        c.execute("INSERT INTO capture_ignored(ignored_at, title, company, fingerprint, canonical_url) "
                  "VALUES (?, ?, ?, ?, ?)", (now_iso(), title, company, fingerprint, canonical_url))


def find_ignored(db: Database, fingerprint: str, canonical_url: str) -> dict | None:
    """Vaga ignorada antes com o mesmo link ou a mesma combinação empresa|cargo|cidade (a mais recente)."""
    with db.read() as c:
        row = c.execute(
            "SELECT * FROM capture_ignored WHERE (? != '' AND canonical_url = ?) OR (? != '' AND fingerprint = ?) "
            "ORDER BY id DESC LIMIT 1", (canonical_url, canonical_url, fingerprint, fingerprint)).fetchone()
    return dict(row) if row else None
