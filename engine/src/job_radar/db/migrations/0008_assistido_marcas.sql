-- 0008: marcas do modo assistido e do modo captura.
-- assisted_opened: links de busca que o usuário abriu (plataforma|termo|local) e quando; a tela mostra
--   "✓ aberta" por 7 dias, depois a marca é apagada (a busca já tem vagas novas).
-- capture_ignored: vagas ignoradas na janelinha de captura, para avisar quando a mesma vaga for copiada de novo.
-- Guarda só dados da VAGA (título, empresa, link); nada do currículo.

CREATE TABLE assisted_opened (
    link_key   TEXT PRIMARY KEY,
    opened_at  TEXT NOT NULL
);

CREATE TABLE capture_ignored (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ignored_at     TEXT NOT NULL,
    title          TEXT NOT NULL DEFAULT '',
    company        TEXT NOT NULL DEFAULT '',
    fingerprint    TEXT NOT NULL DEFAULT '',
    canonical_url  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_capture_ignored_fp ON capture_ignored(fingerprint);
CREATE INDEX ix_capture_ignored_url ON capture_ignored(canonical_url);
