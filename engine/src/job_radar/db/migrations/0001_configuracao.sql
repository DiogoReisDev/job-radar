-- 0001: tabelas de configuração (Etapa 2).
-- As tabelas de execução e de vagas entram em migrações próprias nas Etapas 3 e 4.

CREATE TABLE settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,           -- JSON
    updated_at TEXT NOT NULL
);

-- Perfil único (id = 1), JSON cifrado com DPAPI.
CREATE TABLE profile (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    data       BLOB NOT NULL,
    updated_at TEXT NOT NULL
);

-- Versões de currículo; JSON cifrado com DPAPI. No máximo uma principal.
CREATE TABLE resume_versions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0, 1)),
    data       BLOB NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX ux_resume_one_primary ON resume_versions(is_primary) WHERE is_primary = 1;

-- Fontes de vagas (uma linha por conector previsto).
CREATE TABLE sources (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    url         TEXT NOT NULL,
    tier        INTEGER NOT NULL CHECK (tier BETWEEN 1 AND 4),
    mode        TEXT NOT NULL CHECK (mode IN ('auto', 'assisted', 'manual')),
    enabled     INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    implemented INTEGER NOT NULL DEFAULT 0 CHECK (implemented IN (0, 1)),
    note        TEXT NOT NULL DEFAULT '',
    config      TEXT NOT NULL DEFAULT '{}',
    last_ok_at  TEXT,
    last_error  TEXT
);

-- Páginas de carreira / quadros de ATS das empresas (lista editável).
CREATE TABLE company_boards (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    company     TEXT NOT NULL,
    ats         TEXT NOT NULL DEFAULT 'desconhecido',
    board       TEXT NOT NULL DEFAULT '',
    enabled     INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    verified_at TEXT,
    created_at  TEXT NOT NULL,
    UNIQUE (company, ats, board)
);
