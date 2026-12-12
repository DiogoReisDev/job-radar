import shutil

import pytest

from job_radar.db.connection import Database
from job_radar.db.migrate import MIGRATIONS_DIR, MigrationError, list_migrations, migrate


def _tables(db: Database) -> set[str]:
    with db.read() as c:
        return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_fresh_database_gets_latest_version_without_backup(paths):
    db = Database(paths.db)
    applied = migrate(db, paths.backups)
    assert applied == [n for n, _ in list_migrations()]
    assert db.user_version() == applied[-1]
    assert {"settings", "profile", "resume_versions", "sources", "company_boards"} <= _tables(db)
    assert list(paths.backups.glob("*.db")) == []
    assert migrate(db, paths.backups) == []  # idempotente
    db.close()


def _copy_migrations(tmp_path):
    d = tmp_path / "migs"
    shutil.copytree(MIGRATIONS_DIR, d)
    return d


def test_new_migration_makes_backup_and_keeps_data(paths, tmp_path):
    migs = _copy_migrations(tmp_path)
    db = Database(paths.db)
    migrate(db, paths.backups, migs)
    with db.tx() as c:
        c.execute("INSERT INTO settings VALUES ('teste', '1', 'agora')")
    n = len(list_migrations(migs)) + 1
    (migs / f"{n:04d}_extra.sql").write_text("CREATE TABLE extra (id INTEGER);", encoding="utf-8")

    assert migrate(db, paths.backups, migs) == [n]
    assert len(list(paths.backups.glob("*.db"))) == 1
    with db.read() as c:
        assert c.execute("SELECT value FROM settings WHERE key = 'teste'").fetchone()[0] == "1"
    db.close()


def test_failed_migration_rolls_back(paths, tmp_path):
    migs = _copy_migrations(tmp_path)
    db = Database(paths.db)
    migrate(db, paths.backups, migs)
    before = db.user_version()
    n = before + 1
    (migs / f"{n:04d}_quebrada.sql").write_text(
        "CREATE TABLE parcial (id INTEGER); INSERT INTO tabela_que_nao_existe VALUES (1);", encoding="utf-8"
    )
    with pytest.raises(MigrationError):
        migrate(db, paths.backups, migs)
    assert db.user_version() == before
    assert "parcial" not in _tables(db)
    db.close()


def test_refuses_database_newer_than_app(paths):
    db = Database(paths.db)
    migrate(db, paths.backups)
    db.raw.execute("PRAGMA user_version = 999")
    with pytest.raises(MigrationError, match="mais nova"):
        migrate(db, paths.backups)
    db.close()


def test_migration_sequence_gap_is_rejected(tmp_path):
    d = tmp_path / "gap"
    d.mkdir()
    (d / "0001_a.sql").write_text("SELECT 1;")
    (d / "0003_c.sql").write_text("SELECT 1;")
    with pytest.raises(MigrationError):
        list_migrations(d)


def test_upgrade_v2_to_v3_keeps_queue_and_history(paths, tmp_path):
    """Banco na versão 2 com execução e vagas (TESTE) chega à 3 sem perder nada e com backup."""
    only_v2 = tmp_path / "v2"
    only_v2.mkdir()
    for n, p in list_migrations():
        if n <= 2:
            shutil.copy(p, only_v2 / p.name)
    db = Database(paths.db)
    migrate(db, paths.backups, only_v2)
    with db.tx() as c:
        c.execute("INSERT INTO runs(status, started_at) VALUES ('paused', '2026-12-01T00:00:00+00:00')")
        c.execute("INSERT INTO tasks(run_id, source_id, kind, payload, dedupe_key, status, created_at, updated_at) "
                  "VALUES (1, 't', 'collect', '{}', 'k', 'pending', 'x', 'x')")
        c.execute("INSERT INTO postings(source_id, source_job_id, url, title, first_seen_at, last_seen_at) "
                  "VALUES ('t', '1', 'https://exemplo.invalid/1', '[TESTE] Vaga', 'x', 'x')")
    assert migrate(db, paths.backups) == [n for n, _ in list_migrations() if n > 2]
    with db.read() as c:
        assert tuple(c.execute("SELECT kind, status FROM tasks").fetchone()) == ("collect", "pending")
        assert tuple(c.execute("SELECT source_kind, opportunity_id FROM postings").fetchone()) == ("board", None)
    assert {"opportunities", "run_opportunities", "validations", "http_cache"} <= _tables(db)
    assert list(paths.backups.glob("*v2*.db"))
    with db.tx() as c:  # a fila aceita o novo tipo de tarefa
        c.execute("INSERT INTO tasks(run_id, source_id, kind, payload, dedupe_key, status, created_at, updated_at) "
                  "VALUES (1, 't', 'validate', '{}', 'v', 'pending', 'x', 'x')")
    db.close()


def test_upgrade_v3_to_v4_indexes_existing_opportunities(paths, tmp_path):
    """Banco na versão 3 com vagas (TESTE) chega à 4; o índice de busca é montado a partir do histórico."""
    from job_radar.db.intel_repo import rebuild_text_index_if_needed

    only_v3 = tmp_path / "v3"
    only_v3.mkdir()
    for n, p in list_migrations():
        if n <= 3:
            shutil.copy(p, only_v3 / p.name)
    db = Database(paths.db)
    migrate(db, paths.backups, only_v3)
    with db.tx() as c:
        c.execute("INSERT INTO opportunities(title, company, description, first_found_at, best_url, best_source_id, "
                  "updated_at) VALUES ('[TESTE] Desenvolvedora Python', 'Empresa Teste', 'APIs', 'x', "
                  "'https://exemplo.invalid/1', 't', 'x')")
    assert migrate(db, paths.backups) == [n for n, _ in list_migrations() if n > 3]
    assert {"tracking", "status_history", "rejection_fingerprints", "rejection_keys"} <= _tables(db)
    assert list(paths.backups.glob("*v3*.db"))
    assert rebuild_text_index_if_needed(db) == 1
    with db.read() as c:
        assert c.execute("SELECT rowid FROM opportunities_fts WHERE opportunities_fts MATCH 'desenvolvedora'").fetchone()
    with db.tx() as c, pytest.raises(Exception, match="CHECK"):
        c.execute("INSERT INTO tracking(opportunity_id, status, created_at, updated_at) VALUES (1, 'outro', 'x', 'x')")
    db.close()
