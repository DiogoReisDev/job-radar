-- 0004: gestão de candidaturas (Etapa 5). Tudo aqui é PERMANENTE (nunca apagado por "Limpar execução").
-- tracking.notes e tracking.followup_url ficam CIFRADOS (DPAPI) pelo app: podem ter dados pessoais ou tokens.

CREATE TABLE tracking (
    opportunity_id     INTEGER PRIMARY KEY REFERENCES opportunities(id) ON DELETE CASCADE,
    status             TEXT NOT NULL CHECK (status IN ('enviar', 'enviada', 'sem_interesse', 'arquivada')),
    applied_at         TEXT,
    applied_via_source TEXT,
    original_url       TEXT,
    followup_url       BLOB,
    notes              BLOB,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);
CREATE INDEX ix_tracking_status ON tracking(status);

CREATE TABLE status_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    from_status    TEXT NOT NULL,
    to_status      TEXT NOT NULL,
    at             TEXT NOT NULL,
    note           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_status_history_opp ON status_history(opportunity_id, at);

-- Vagas que o usuário não quer ver de novo ("Não tenho interesse" ou excluídas com "não mostrar de novo").
-- opportunity_id vira NULL quando a vaga é excluída: o bloqueio continua valendo.
CREATE TABLE rejection_fingerprints (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id INTEGER REFERENCES opportunities(id) ON DELETE SET NULL,
    title          TEXT NOT NULL DEFAULT '',
    company        TEXT NOT NULL DEFAULT '',
    fingerprint    TEXT NOT NULL DEFAULT '',
    company_norm   TEXT NOT NULL DEFAULT '',
    title_norm     TEXT NOT NULL DEFAULT '',
    simhash        INTEGER,
    city           TEXT,
    seniority      TEXT,
    created_at     TEXT NOT NULL
);
CREATE INDEX ix_rejection_fp ON rejection_fingerprints(fingerprint);
CREATE INDEX ix_rejection_company ON rejection_fingerprints(company_norm);
CREATE INDEX ix_rejection_opp ON rejection_fingerprints(opportunity_id);

CREATE TABLE rejection_keys (
    rejection_id INTEGER NOT NULL REFERENCES rejection_fingerprints(id) ON DELETE CASCADE,
    key          TEXT NOT NULL,
    PRIMARY KEY (key, rejection_id)
);

-- Busca por texto no histórico (sem acentos). Mantida pelo app a cada gravação de oportunidade.
CREATE VIRTUAL TABLE opportunities_fts USING fts5(
    title, company, description, content='', contentless_delete=1, tokenize='unicode61 remove_diacritics 2'
)
