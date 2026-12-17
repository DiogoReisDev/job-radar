-- 0009: arquivo (PDF/Word) de cada currículo, pronto para o usuário anexar nas candidaturas.
-- O arquivo fica em <pasta de dados>/curriculos com o nome de envio; aqui fica só o nome e quando entrou.
-- file_name vazio = currículo sem arquivo (não é indicado para envio).

ALTER TABLE resume_versions ADD COLUMN file_name TEXT NOT NULL DEFAULT '';
ALTER TABLE resume_versions ADD COLUMN file_added_at TEXT;
CREATE UNIQUE INDEX ux_resume_file_name ON resume_versions(file_name COLLATE NOCASE) WHERE file_name <> '';
