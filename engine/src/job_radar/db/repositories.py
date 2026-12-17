"""Único lugar com SQL das tabelas de configuração."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .connection import Database, now_iso


class NotFound(LookupError):
    pass


# ---------- settings (chave/valor JSON) ----------

def settings_get_all(db: Database) -> dict[str, Any]:
    with db.read() as c:
        rows = c.execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: json.loads(r["value"]) for r in rows}


def settings_put_many(db: Database, values: dict[str, Any]) -> None:
    ts = now_iso()
    with db.tx() as c:
        c.executemany(
            "INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            [(k, json.dumps(v, ensure_ascii=False), ts) for k, v in values.items()],
        )


# ---------- profile (blob cifrado) ----------

def profile_get(db: Database) -> tuple[bytes, str] | None:
    with db.read() as c:
        row = c.execute("SELECT data, updated_at FROM profile WHERE id = 1").fetchone()
    return (bytes(row["data"]), row["updated_at"]) if row else None


def profile_put(db: Database, blob: bytes) -> str:
    ts = now_iso()
    with db.tx() as c:
        c.execute(
            "INSERT INTO profile(id, data, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            (blob, ts),
        )
    return ts


# ---------- resume_versions ----------

_RESUME_COLS = "id, name, is_primary, data, created_at, updated_at, file_name, file_added_at"

def resumes_list(db: Database) -> list[sqlite3.Row]:
    with db.read() as c:
        return c.execute(
            f"SELECT {_RESUME_COLS} FROM resume_versions "
            "ORDER BY is_primary DESC, name COLLATE NOCASE"
        ).fetchall()


def resume_get(db: Database, resume_id: int) -> sqlite3.Row:
    with db.read() as c:
        row = c.execute(
            f"SELECT {_RESUME_COLS} FROM resume_versions WHERE id = ?",
            (resume_id,),
        ).fetchone()
    if not row:
        raise NotFound(f"Currículo {resume_id} não encontrado.")
    return row


def resume_insert(db: Database, name: str, blob: bytes) -> int:
    ts = now_iso()
    with db.tx() as c:
        has_primary = c.execute("SELECT 1 FROM resume_versions WHERE is_primary = 1").fetchone()
        cur = c.execute(
            "INSERT INTO resume_versions(name, is_primary, data, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (name, 0 if has_primary else 1, blob, ts, ts),
        )
        return int(cur.lastrowid)


def resume_update(db: Database, resume_id: int, name: str, blob: bytes) -> None:
    with db.tx() as c:
        cur = c.execute(
            "UPDATE resume_versions SET name = ?, data = ?, updated_at = ? WHERE id = ?",
            (name, blob, now_iso(), resume_id),
        )
        if cur.rowcount == 0:
            raise NotFound(f"Currículo {resume_id} não encontrado.")


def resume_set_file(db: Database, resume_id: int, file_name: str) -> None:
    """`file_name` vazio = tirar o arquivo. Não mexe em `updated_at` (o conteúdo do currículo não mudou)."""
    with db.tx() as c:
        cur = c.execute("UPDATE resume_versions SET file_name = ?, file_added_at = ? WHERE id = ?",
                        (file_name, now_iso() if file_name else None, resume_id))
        if cur.rowcount == 0:
            raise NotFound(f"Currículo {resume_id} não encontrado.")


def resume_set_primary(db: Database, resume_id: int) -> None:
    with db.tx() as c:
        if not c.execute("SELECT 1 FROM resume_versions WHERE id = ?", (resume_id,)).fetchone():
            raise NotFound(f"Currículo {resume_id} não encontrado.")
        c.execute("UPDATE resume_versions SET is_primary = 0 WHERE is_primary = 1")
        c.execute("UPDATE resume_versions SET is_primary = 1 WHERE id = ?", (resume_id,))


def resume_delete(db: Database, resume_id: int) -> None:
    with db.tx() as c:
        row = c.execute("SELECT is_primary FROM resume_versions WHERE id = ?", (resume_id,)).fetchone()
        if not row:
            raise NotFound(f"Currículo {resume_id} não encontrado.")
        c.execute("DELETE FROM resume_versions WHERE id = ?", (resume_id,))
        if row["is_primary"]:
            # Promove o mais recente para principal, se sobrar algum.
            c.execute(
                "UPDATE resume_versions SET is_primary = 1 WHERE id = "
                "(SELECT id FROM resume_versions ORDER BY updated_at DESC LIMIT 1)"
            )


# ---------- sources ----------

_SOURCE_COLS = "id, name, url, tier, mode, enabled, implemented, note, last_ok_at, last_error"


def sources_list(db: Database) -> list[sqlite3.Row]:
    with db.read() as c:
        return c.execute(f"SELECT {_SOURCE_COLS} FROM sources ORDER BY tier, name COLLATE NOCASE").fetchall()


def source_set_enabled(db: Database, source_id: str, enabled: bool) -> None:
    with db.tx() as c:
        cur = c.execute("UPDATE sources SET enabled = ? WHERE id = ?", (int(enabled), source_id))
        if cur.rowcount == 0:
            raise NotFound(f"Fonte '{source_id}' não encontrada.")


def sources_seed(db: Database, rows: list[dict[str, Any]]) -> None:
    """Insere fontes que ainda não existem; atualiza só metadados fixos (nome, url, tier, modo, nota).

    Nunca mexe em `enabled` (escolha do usuário).
    """
    with db.tx() as c:
        for r in rows:
            c.execute(
                "INSERT INTO sources(id, name, url, tier, mode, note, implemented) "
                "VALUES (:id, :name, :url, :tier, :mode, :note, :implemented) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, url = excluded.url, tier = excluded.tier, "
                "mode = excluded.mode, note = excluded.note, implemented = excluded.implemented",
                {**r, "implemented": int(bool(r.get("implemented", False)))},
            )


# ---------- company_boards ----------

_COMPANY_COLS = "id, company, ats, board, enabled, verified_at, created_at"


def companies_list(db: Database) -> list[sqlite3.Row]:
    with db.read() as c:
        return c.execute(f"SELECT {_COMPANY_COLS} FROM company_boards ORDER BY company COLLATE NOCASE").fetchall()


def company_insert(db: Database, company: str, ats: str, board: str, enabled: bool) -> int:
    with db.tx() as c:
        cur = c.execute(
            "INSERT INTO company_boards(company, ats, board, enabled, created_at) VALUES (?, ?, ?, ?, ?)",
            (company, ats, board, int(enabled), now_iso()),
        )
        return int(cur.lastrowid)


def company_update(db: Database, company_id: int, company: str, ats: str, board: str, enabled: bool) -> None:
    with db.tx() as c:
        cur = c.execute(
            "UPDATE company_boards SET company = ?, ats = ?, board = ?, enabled = ?, "
            "verified_at = CASE WHEN ats = ? AND board = ? THEN verified_at ELSE NULL END WHERE id = ?",
            (company, ats, board, int(enabled), ats, board, company_id),
        )
        if cur.rowcount == 0:
            raise NotFound(f"Empresa {company_id} não encontrada.")


def company_set_board(db: Database, company_id: int, ats: str, board: str, verified: bool) -> None:
    """Grava o quadro descoberto/verificado por uma consulta real (verified_at = agora)."""
    with db.tx() as c:
        cur = c.execute("UPDATE company_boards SET ats = ?, board = ?, verified_at = ? WHERE id = ?",
                        (ats, board, now_iso() if verified else None, company_id))
        if cur.rowcount == 0:
            raise NotFound(f"Empresa {company_id} não encontrada.")


def company_delete(db: Database, company_id: int) -> None:
    with db.tx() as c:
        cur = c.execute("DELETE FROM company_boards WHERE id = ?", (company_id,))
        if cur.rowcount == 0:
            raise NotFound(f"Empresa {company_id} não encontrada.")


def companies_seed_if_empty(db: Database, names: list[str]) -> None:
    with db.tx() as c:
        if c.execute("SELECT 1 FROM company_boards LIMIT 1").fetchone():
            return
        ts = now_iso()
        c.executemany(
            "INSERT INTO company_boards(company, created_at) VALUES (?, ?)", [(n, ts) for n in names]
        )
