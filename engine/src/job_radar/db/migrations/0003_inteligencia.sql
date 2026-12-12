-- 0003: inteligência de vagas (Etapa 4).
-- opportunities = vaga deduplicada (PERMANENTE). postings ganham o vínculo com ela.
-- run_opportunities = vagas da execução (TEMPORÁRIO, apagado por "Limpar execução").
-- validations e http_cache são CACHE: expiram sozinhos e não são histórico.

CREATE TABLE opportunities (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    title                TEXT NOT NULL,
    company              TEXT NOT NULL DEFAULT '',
    company_norm         TEXT NOT NULL DEFAULT '',
    title_norm           TEXT NOT NULL DEFAULT '',
    fingerprint          TEXT NOT NULL DEFAULT '',
    description          TEXT NOT NULL DEFAULT '',
    description_hash     TEXT NOT NULL DEFAULT '',
    simhash              INTEGER,
    location_raw         TEXT NOT NULL DEFAULT '',
    city                 TEXT,
    state                TEXT,
    modality             TEXT,
    remote_abroad        INTEGER NOT NULL DEFAULT 0,
    seniority            TEXT,
    contract             TEXT,
    years_required       INTEGER,
    salary_min           REAL,
    salary_max           REAL,
    category             TEXT,
    requirements         TEXT NOT NULL DEFAULT '{}',
    posted_at            TEXT,
    first_found_at       TEXT NOT NULL,
    best_url             TEXT NOT NULL,
    best_source_id       TEXT NOT NULL,
    official_apply_url   TEXT,
    is_test              INTEGER NOT NULL DEFAULT 0,
    activity_state       TEXT NOT NULL DEFAULT 'pendente',
    activity_evidence    TEXT NOT NULL DEFAULT '[]',
    last_validated_at    TEXT,
    fit_score            INTEGER,
    fit_details          TEXT NOT NULL DEFAULT '{}',
    fit_blocked          INTEGER NOT NULL DEFAULT 0,
    reliability_score    INTEGER,
    reliability_details  TEXT NOT NULL DEFAULT '{}',
    updated_at           TEXT NOT NULL
);
CREATE INDEX ix_opp_fingerprint ON opportunities(fingerprint);
CREATE INDEX ix_opp_company ON opportunities(company_norm);
CREATE INDEX ix_opp_fit ON opportunities(fit_score);

ALTER TABLE postings ADD COLUMN canonical_url TEXT;
ALTER TABLE postings ADD COLUMN ats_key TEXT;
ALTER TABLE postings ADD COLUMN source_kind TEXT NOT NULL DEFAULT 'board';
ALTER TABLE postings ADD COLUMN opportunity_id INTEGER REFERENCES opportunities(id) ON DELETE SET NULL;
CREATE INDEX ix_postings_opp ON postings(opportunity_id);
CREATE INDEX ix_postings_canon ON postings(canonical_url);
CREATE INDEX ix_postings_ats ON postings(ats_key);

CREATE TABLE run_opportunities (
    run_id         INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    opportunity_id INTEGER NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    source_id      TEXT NOT NULL,
    added_at       TEXT NOT NULL,
    PRIMARY KEY (run_id, opportunity_id)
);
CREATE INDEX ix_run_opp_source ON run_opportunities(run_id, source_id);

CREATE TABLE validations (
    url        TEXT PRIMARY KEY,
    state      TEXT NOT NULL,
    evidence   TEXT NOT NULL DEFAULT '[]',
    checked_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE http_cache (
    url           TEXT PRIMARY KEY,
    etag          TEXT,
    last_modified TEXT,
    headers       TEXT NOT NULL DEFAULT '{}',
    body          BLOB NOT NULL,
    fetched_at    TEXT NOT NULL
);

-- A fila passa a ter tarefas de validação, além das de coleta.
CREATE TABLE tasks_new (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_id       TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('collect', 'validate')),
    payload         TEXT NOT NULL,
    dedupe_key      TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('pending', 'running', 'done', 'failed', 'skipped')),
    attempts        INTEGER NOT NULL DEFAULT 0,
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (run_id, dedupe_key)
);
INSERT INTO tasks_new SELECT id, run_id, source_id, kind, payload, dedupe_key, status, attempts, error, created_at, updated_at FROM tasks;
DROP TABLE tasks;
ALTER TABLE tasks_new RENAME TO tasks;
CREATE INDEX ix_tasks_claim ON tasks(run_id, source_id, status, id)
