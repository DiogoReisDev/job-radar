"""SQL da execução de buscas: runs, estado por fonte, fila de tarefas e vagas coletadas.

Contagem de progresso: `tasks_done` = tarefas processadas (concluídas, com falha ou puladas).
`tasks_total` só é confiável quando `total_known = 1` (a fonte informou o total de páginas).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .connection import Database, now_iso

ACTIVE_RUN = ("running", "paused")
FINISHED_TASK = ("done", "failed", "skipped")


# ---------- runs ----------

def active_run(db: Database) -> sqlite3.Row | None:
    with db.read() as c:
        return c.execute("SELECT * FROM runs WHERE status IN ('running', 'paused') ORDER BY id DESC LIMIT 1").fetchone()


def latest_run(db: Database) -> sqlite3.Row | None:
    with db.read() as c:
        return c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()


def get_run(db: Database, run_id: int) -> sqlite3.Row | None:
    with db.read() as c:
        return c.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()


def create_run(db: Database, settings: dict[str, Any], sources: list[dict[str, Any]],
               tasks: list[tuple[str, dict, str]]) -> int:
    """sources: [{id, name, is_test}]; tasks: [(source_id, payload, dedupe_key)]."""
    ts = now_iso()
    with db.tx() as c:
        run_id = int(c.execute(
            "INSERT INTO runs(status, started_at, settings_snapshot) VALUES ('running', ?, ?)",
            (ts, json.dumps(settings, ensure_ascii=False)),
        ).lastrowid)
        for s in sources:
            n = sum(1 for t in tasks if t[0] == s["id"])
            c.execute(
                "INSERT INTO run_sources(run_id, source_id, source_name, is_test, status, tasks_total, updated_at) "
                "VALUES (?, ?, ?, ?, 'aguardando', ?, ?)",
                (run_id, s["id"], s["name"], int(s.get("is_test", False)), n, ts),
            )
        c.executemany(
            "INSERT OR IGNORE INTO tasks(run_id, source_id, kind, payload, dedupe_key, status, created_at, updated_at) "
            "VALUES (?, ?, 'collect', ?, ?, 'pending', ?, ?)",
            [(run_id, sid, json.dumps(p, ensure_ascii=False), key, ts, ts) for sid, p, key in tasks],
        )
    return run_id


def set_run_status(db: Database, run_id: int, status: str) -> None:
    ts = now_iso()
    with db.tx() as c:
        c.execute(
            "UPDATE runs SET status = ?, "
            "paused_at = CASE WHEN ? = 'paused' THEN ? ELSE paused_at END, "
            "finished_at = CASE WHEN ? IN ('done', 'stopped') THEN ? ELSE finished_at END WHERE id = ?",
            (status, status, ts, status, ts, run_id),
        )


def recover_interrupted(db: Database) -> int:
    """Após fechamento abrupto: execuções 'running' viram 'paused' e tarefas em andamento voltam à fila."""
    ts = now_iso()
    with db.tx() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM runs WHERE status = 'running'")]
        for rid in ids:
            c.execute("UPDATE runs SET status = 'paused', paused_at = ? WHERE id = ?", (ts, rid))
            c.execute("UPDATE tasks SET status = 'pending', updated_at = ? WHERE run_id = ? AND status = 'running'",
                      (ts, rid))
            c.execute(
                "UPDATE run_sources SET status = 'pausada', updated_at = ? "
                "WHERE run_id = ? AND status IN ('aguardando', 'coletando')", (ts, rid))
    return len(ids)


def delete_run(db: Database, run_id: int) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM runs WHERE id = ?", (run_id,))


# ---------- run_sources ----------

def set_source_status(db: Database, run_id: int, source_id: str, status: str, last_error: str | None = None) -> None:
    with db.tx() as c:
        c.execute(
            "UPDATE run_sources SET status = ?, last_error = COALESCE(?, last_error), updated_at = ? "
            "WHERE run_id = ? AND source_id = ?",
            (status, last_error, now_iso(), run_id, source_id),
        )


def set_unfinished_sources(db: Database, run_id: int, status: str) -> None:
    with db.tx() as c:
        c.execute(
            "UPDATE run_sources SET status = ?, updated_at = ? WHERE run_id = ? "
            "AND status NOT IN ('concluida', 'erro', 'bloqueada')",
            (status, now_iso(), run_id),
        )


def source_rows(db: Database, run_id: int) -> list[sqlite3.Row]:
    with db.read() as c:
        return c.execute("SELECT * FROM run_sources WHERE run_id = ? ORDER BY is_test, source_name", (run_id,)).fetchall()


def reconcile_source_counts(db: Database, run_id: int, source_id: str) -> None:
    """Ao fim de uma fonte, alinha os totais com a fila real."""
    with db.tx() as c:
        total, finished = c.execute(
            "SELECT COUNT(*), SUM(status IN ('done', 'failed', 'skipped')) FROM tasks WHERE run_id = ? AND source_id = ?",
            (run_id, source_id),
        ).fetchone()
        c.execute(
            "UPDATE run_sources SET tasks_total = ?, tasks_done = ?, updated_at = ? WHERE run_id = ? AND source_id = ?",
            (total, finished or 0, now_iso(), run_id, source_id),
        )


# ---------- tasks ----------

def claim_task(db: Database, run_id: int, source_id: str) -> sqlite3.Row | None:
    with db.tx() as c:
        row = c.execute(
            "SELECT * FROM tasks WHERE run_id = ? AND source_id = ? AND status = 'pending' ORDER BY id LIMIT 1",
            (run_id, source_id),
        ).fetchone()
        if row is None:
            return None
        c.execute("UPDATE tasks SET status = 'running', attempts = attempts + 1, updated_at = ? WHERE id = ?",
                  (now_iso(), row["id"]))
        return row


def reset_task(db: Database, task_id: int) -> None:
    """Tarefa interrompida por pausa: volta para a fila (é idempotente)."""
    with db.tx() as c:
        c.execute("UPDATE tasks SET status = 'pending', updated_at = ? WHERE id = ? AND status = 'running'",
                  (now_iso(), task_id))


def complete_task(db: Database, task: sqlite3.Row, postings: list[dict[str, Any]],
                  next_task: tuple[dict, str] | None) -> tuple[int, list[int]]:
    """Grava vagas, conclui a tarefa e enfileira a próxima página — tudo numa transação.

    Devolve (quantas vagas foram ligadas a esta execução pela primeira vez, ids de todas as vagas gravadas).
    """
    run_id, source_id = task["run_id"], task["source_id"]
    ts = now_iso()
    with db.tx() as c:
        linked = 0
        ids: list[int] = []
        for p in postings:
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
            pid = c.execute("SELECT id FROM postings WHERE source_id = ? AND source_job_id = ?",
                            (source_id, p["source_job_id"])).fetchone()[0]
            ids.append(pid)
            linked += c.execute(
                "INSERT OR IGNORE INTO run_postings(run_id, posting_id, source_id) VALUES (?, ?, ?)",
                (run_id, pid, source_id),
            ).rowcount
        c.execute("UPDATE tasks SET status = 'done', error = NULL, updated_at = ? WHERE id = ?", (ts, task["id"]))
        added_total = 0
        unknown = 0
        payload = json.loads(task["payload"])
        if next_task:
            nxt_payload, key = next_task
            inserted = c.execute(
                "INSERT OR IGNORE INTO tasks(run_id, source_id, kind, payload, dedupe_key, status, created_at, "
                "updated_at) VALUES (?, ?, 'collect', ?, ?, 'pending', ?, ?)",
                (run_id, source_id, json.dumps(nxt_payload, ensure_ascii=False), key, ts, ts),
            ).rowcount
            known = nxt_payload.get("total_pages")
            if inserted and known is None:
                added_total, unknown = 1, 1
            elif inserted and payload.get("total_pages") is None:
                # Primeira página que revelou o total: conta todas as páginas restantes de uma vez.
                added_total = known - payload["page"]
        c.execute(
            "UPDATE run_sources SET tasks_done = tasks_done + 1, tasks_total = tasks_total + ?, "
            "total_known = CASE WHEN ? THEN 0 ELSE total_known END, collected = collected + ?, updated_at = ? "
            "WHERE run_id = ? AND source_id = ?",
            (added_total, unknown, linked, ts, run_id, source_id),
        )
    return linked, ids


def enqueue_validations(db: Database, run_id: int, source_id: str, jobs: list[tuple[dict, str]]) -> int:
    """Põe tarefas de validação na fila da fonte. Repetidas (mesma vaga na execução) são ignoradas."""
    if not jobs:
        return 0
    ts = now_iso()
    with db.tx() as c:
        n = 0
        for payload, key in jobs:
            n += c.execute(
                "INSERT OR IGNORE INTO tasks(run_id, source_id, kind, payload, dedupe_key, status, created_at, updated_at) "
                "VALUES (?, ?, 'validate', ?, ?, 'pending', ?, ?)",
                (run_id, source_id, json.dumps(payload, ensure_ascii=False), key, ts, ts)).rowcount
        c.execute("UPDATE run_sources SET tasks_total = tasks_total + ?, updated_at = ? WHERE run_id = ? AND source_id = ?",
                  (n, ts, run_id, source_id))
    return n


def finish_task(db: Database, task: sqlite3.Row) -> None:
    """Conclui uma tarefa sem vagas (ex.: validação)."""
    ts = now_iso()
    with db.tx() as c:
        c.execute("UPDATE tasks SET status = 'done', error = NULL, updated_at = ? WHERE id = ?", (ts, task["id"]))
        c.execute("UPDATE run_sources SET tasks_done = tasks_done + 1, updated_at = ? WHERE run_id = ? AND source_id = ?",
                  (ts, task["run_id"], task["source_id"]))


def fail_task(db: Database, task: sqlite3.Row, message: str) -> None:
    ts = now_iso()
    with db.tx() as c:
        c.execute("UPDATE tasks SET status = 'failed', error = ?, updated_at = ? WHERE id = ?", (message, ts, task["id"]))
        c.execute(
            # Depois que a fonte foi encerrada (erro/bloqueio), a mensagem final não é sobrescrita.
            "UPDATE run_sources SET tasks_done = tasks_done + 1, errors = errors + 1, "
            "last_error = CASE WHEN status IN ('erro', 'bloqueada') THEN last_error ELSE ? END, updated_at = ? "
            "WHERE run_id = ? AND source_id = ?",
            (message, ts, task["run_id"], task["source_id"]),
        )


def skip_pending(db: Database, run_id: int, source_id: str | None = None) -> int:
    ts = now_iso()
    with db.tx() as c:
        if source_id is None:
            n = c.execute("UPDATE tasks SET status = 'skipped', updated_at = ? WHERE run_id = ? AND status = 'pending'",
                          (ts, run_id)).rowcount
            c.execute(
                "UPDATE run_sources SET tasks_done = (SELECT COUNT(*) FROM tasks t WHERE t.run_id = run_sources.run_id "
                "AND t.source_id = run_sources.source_id AND t.status IN ('done', 'failed', 'skipped')) WHERE run_id = ?",
                (run_id,))
            return n
        n = c.execute(
            "UPDATE tasks SET status = 'skipped', updated_at = ? WHERE run_id = ? AND source_id = ? AND status = 'pending'",
            (ts, run_id, source_id),
        ).rowcount
        c.execute("UPDATE run_sources SET tasks_done = tasks_done + ? WHERE run_id = ? AND source_id = ?",
                  (n, run_id, source_id))
        return n


def task_counts(db: Database, run_id: int) -> dict[str, int]:
    with db.read() as c:
        return {r[0]: r[1] for r in c.execute(
            "SELECT status, COUNT(*) FROM tasks WHERE run_id = ? GROUP BY status", (run_id,))}


# ---------- vagas da execução ----------

def run_postings(db: Database, run_id: int, source_id: str | None, limit: int, offset: int = 0) -> list[sqlite3.Row]:
    sql = ("SELECT p.id, p.source_id, p.title, p.company, p.location_raw, p.url, p.posted_at, p.is_test, "
           "p.first_seen_at FROM run_postings rp JOIN postings p ON p.id = rp.posting_id WHERE rp.run_id = ?")
    args: list[Any] = [run_id]
    if source_id:
        sql += " AND rp.source_id = ?"
        args.append(source_id)
    sql += " ORDER BY p.source_id, p.id LIMIT ? OFFSET ?"
    args += [limit, offset]
    with db.read() as c:
        return c.execute(sql, args).fetchall()


def postings_total(db: Database) -> int:
    with db.read() as c:
        return int(c.execute("SELECT COUNT(*) FROM postings").fetchone()[0])
