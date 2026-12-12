-- 0005: cache da IA opcional (Etapa 6, item 7). Resultado da extração de requisitos por texto da vaga
-- (hash de modelo + título + descrição). É CACHE: pode ser apagado sem perder nada do usuário.
-- Guarda só o que a IA leu da VAGA; nada do currículo/perfil vai para a IA nem para esta tabela.

CREATE TABLE ai_cache (
    text_hash   TEXT PRIMARY KEY,
    model       TEXT NOT NULL,
    result      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
