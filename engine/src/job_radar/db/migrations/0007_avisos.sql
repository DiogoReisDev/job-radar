-- 0007: avisos (sininho) de vagas compatíveis nas empresas seguidas (tela Empresas, caixa "Seguir").
-- notifications: um aviso por empresa por busca. notified_opportunities: cada vaga só gera aviso uma vez.
-- Guarda só dados da VAGA (empresa, título, nota); nada do currículo.

CREATE TABLE notifications (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at       TEXT NOT NULL,
    kind             TEXT NOT NULL DEFAULT 'empresa_seguida',
    company          TEXT NOT NULL,
    title            TEXT NOT NULL,
    body             TEXT NOT NULL,
    opportunity_ids  TEXT NOT NULL DEFAULT '[]',
    read_at          TEXT
);
CREATE INDEX idx_notifications_unread ON notifications(read_at);

CREATE TABLE notified_opportunities (
    opportunity_id  INTEGER PRIMARY KEY REFERENCES opportunities(id) ON DELETE CASCADE,
    notified_at     TEXT NOT NULL
);
