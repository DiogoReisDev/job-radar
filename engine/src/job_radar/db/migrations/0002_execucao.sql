-- 0002: execução de buscas (Etapa 3).
-- runs, run_sources, tasks e run_postings são TEMPORÁRIOS (apagados por "Limpar execução").
-- postings é PERMANENTE (histórico de tudo que já foi visto, base da deduplicação da Etapa 4).

CREATE TABLE runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    status            TEXT NOT NULL CHECK (status IN ('running', 'paused', 'stopped', 'done')),
    started_at        TEXT NOT NULL,
    paused_at         TEXT,
    finished_at       TEXT,
    settings_snapshot TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE run_sources (
    run_id      INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_id   TEXT NOT NULL,
    source_name TEXT NOT NULL,
    is_test     INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL,
    tasks_total INTEGER NOT NULL DEFAULT 0,
    tasks_done  INTEGER NOT NULL DEFAULT 0,
    total_known INTEGER NOT NULL DEFAULT 1,
    collected   INTEGER NOT NULL DEFAULT 0,
    validated   INTEGER NOT NULL DEFAULT 0,
    approved    INTEGER NOT NULL DEFAULT 0,
    discarded   INTEGER NOT NULL DEFAULT 0,
    errors      INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT,
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (run_id, source_id)
);

CREATE TABLE tasks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_id       TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('collect')),
    payload         TEXT NOT NULL,
    dedupe_key      TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('pending', 'running', 'done', 'failed', 'skipped')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (run_id, dedupe_key)
);
CREATE INDEX ix_tasks_claim ON tasks(run_id, source_id, status, id);

CREATE TABLE postings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id     TEXT NOT NULL,
    source_job_id TEXT NOT NULL,
    url           TEXT NOT NULL,
    apply_url     TEXT,
    title         TEXT NOT NULL,
    company       TEXT NOT NULL DEFAULT '',
    location_raw  TEXT NOT NULL DEFAULT '',
    description   TEXT NOT NULL DEFAULT '',
    posted_at     TEXT,
    raw           TEXT NOT NULL DEFAULT '{}',
    is_test       INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL,
    UNIQUE (source_id, source_job_id)
);

CREATE TABLE run_postings (
    run_id     INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    posting_id INTEGER NOT NULL REFERENCES postings(id) ON DELETE CASCADE,
    source_id  TEXT NOT NULL,
    PRIMARY KEY (run_id, posting_id)
);
CREATE INDEX ix_run_postings_source ON run_postings(run_id, source_id);
