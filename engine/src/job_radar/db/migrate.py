"""Migrações numeradas (NNNN_nome.sql) controladas por PRAGMA user_version.

Regras:
- Antes de aplicar qualquer migração num banco que já tem dados, faz cópia em backups/.
- Cada migração roda numa transação; se falhar, nada dela fica aplicado.
- Banco de versão mais nova que o app: recusa abrir (evita estragar dados).
"""

from __future__ import annotations

import logging
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from .connection import Database

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_NAME = re.compile(r"^(\d{4})_[\w-]+\.sql$")
KEEP_BACKUPS = 10


class MigrationError(RuntimeError):
    pass


def list_migrations(directory: Path = MIGRATIONS_DIR) -> list[tuple[int, Path]]:
    found: list[tuple[int, Path]] = []
    for p in directory.iterdir():
        m = _NAME.match(p.name)
        if m:
            found.append((int(m.group(1)), p))
    found.sort()
    numbers = [n for n, _ in found]
    if numbers != list(range(1, len(numbers) + 1)):
        raise MigrationError(f"Migrações fora de sequência: {numbers}")
    return found


def backup(db: Database, backups_dir: Path, label: str) -> Path:
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backups_dir / f"jobradar-{stamp}-{label}.db"
    dest = sqlite3.connect(target)
    try:
        with db.read() as conn:
            conn.backup(dest)
    finally:
        dest.close()
    old = sorted(backups_dir.glob("jobradar-*.db"))
    for p in old[:-KEEP_BACKUPS]:
        p.unlink(missing_ok=True)
    log.info("Backup do banco criado: %s", target.name)
    return target


def migrate(db: Database, backups_dir: Path, directory: Path = MIGRATIONS_DIR) -> list[int]:
    migrations = list_migrations(directory)
    latest = migrations[-1][0] if migrations else 0
    current = db.user_version()
    if current > latest:
        raise MigrationError(
            f"O banco está na versão {current}, mais nova que este app ({latest}). "
            "Atualize o Job Radar; o banco não foi alterado."
        )
    pending = [(n, p) for n, p in migrations if n > current]
    if not pending:
        return []
    if current > 0:
        backup(db, backups_dir, f"v{current}")
    applied: list[int] = []
    conn = db.raw
    for number, path in pending:
        sql = path.read_text(encoding="utf-8")
        with db.read():
            try:
                conn.execute("BEGIN IMMEDIATE")
                for statement in _split(sql):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {number}")
                conn.execute("COMMIT")
            except Exception as exc:
                conn.execute("ROLLBACK")
                raise MigrationError(f"Falha na migração {path.name}: {exc}") from exc
        applied.append(number)
        log.info("Migração aplicada: %s", path.name)
    return applied


def _split(sql: str) -> list[str]:
    """Divide o script em comandos. Migrações não usam ';' dentro de strings ou triggers."""
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
