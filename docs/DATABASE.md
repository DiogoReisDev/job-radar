# Job Radar — Banco de dados

> Status:
> - **0001_configuracao (Etapa 2):** `settings`, `profile`, `resume_versions`, `sources` (+ `implemented`, `note`), `company_boards`.
> - **0002_execucao (Etapa 3):** `runs`, `run_sources` (+ `source_name`, `is_test`, `total_known`), `tasks` (só `kind='collect'` por enquanto; sem `next_attempt_at` — retentativas ficam no HttpClient), `postings` (permanente; ainda sem `opportunity_id`/`canonical_url`), `run_postings` (no lugar de `run_opportunities` até existir deduplicação).
> - **0003_inteligencia (Etapa 4):** `opportunities` (permanente; com `fit_details`/`reliability_details`/`activity_evidence` em JSON, `fit_blocked`, `requirements` = fatos extraídos), `postings` + `canonical_url`, `ats_key`, `source_kind`, `opportunity_id`; `run_opportunities` (temporário); `validations` e `http_cache` (cache; corpo comprimido, até 2 MB, 7 dias); `tasks` recriada para aceitar `kind='validate'`. Ranking não é gravado (calculado na consulta), por isso `run_opportunities` não tem `rank`/`bucket`.
> - **0004_candidaturas (Etapa 5):** `tracking`, `status_history`, `rejection_fingerprints` + `rejection_keys`, `opportunities_fts` (FTS5 sem conteúdo próprio, `remove_diacritics 2`; mantido pelo app a cada gravação e refeito na abertura se ficar fora de sincronia).
> - Ainda **proposta**: `validation_log`. `ai_cache` criada na 0005 e apagada na 0006 (IA removida em 12/12/2026).
> Toda mudança é por migração numerada; nunca editar uma migração já aplicada.

SQLite em `%LOCALAPPDATA%\JobRadar\jobradar.db`, modo WAL, `foreign_keys=ON`.
Migrações: arquivos `engine/src/job_radar/db/migrations/NNNN_descricao.sql`, versão em `PRAGMA user_version`. **Antes de migrar, o app copia o banco para `backups/`.** Nenhuma migração apaga dados do usuário sem passo de cópia.

## Separação de dados

| Grupo | Tabelas | Pode ser limpo por "Limpar execução"? |
|---|---|---|
| Configuração | `settings`, `profile`, `resume_versions`, `sources`, `company_boards` | Não |
| Permanente | `opportunities`, `opportunity_links`, `tracking`, `status_history`, `rejection_fingerprints` | **Nunca** |
| Execução (temporário) | `runs`, `run_sources`, `tasks`, `run_opportunities` | Sim |
| Cache | `http_cache`, `validations` (cache) | Expira sozinho; não é histórico |
| Histórico de validação | `validation_log` | Não (compactado com o tempo) |

## Tabelas

### Configuração
- **settings** (`key` PK, `value` JSON, `updated_at`) — limites, pontuação mínima, faixas de nota, vagas por plataforma (padrão 10), cache TTL etc.
- **profile** (`id`=1, `data` JSON cifrado, `updated_at`) — dados pessoais/profissionais, localizações, modalidades, contratos, senioridades, salário mínimo, áreas prioritárias, palavras positivas/negativas.
- **resume_versions** (`id`, `name`, `is_primary`, `data` JSON cifrado: experiência, formação, projetos, competências, tecnologias com nível declarado, idiomas, foco e idioma do arquivo; `created_at`, `updated_at`; 0009: `file_name`, `file_added_at`). O arquivo em si (PDF/Word para enviar) fica em `curriculos/`, sem cifra; `file_name` vazio = sem arquivo.
- **sources** (`id` texto PK = id do conector, `enabled`, `tier`, `mode` auto/assisted/manual, `config` JSON, `last_ok_at`, `last_error`).
- **company_boards** (`id`, `company`, `ats` gupy/greenhouse/lever/ashby/workday/…/`site`, `board_token_or_url`, `enabled`, `verified_at`) — lista editável de páginas de carreira.

### Execução
- **runs** (`id`, `status` running/paused/stopped/done, `started_at`, `paused_at`, `finished_at`, `settings_snapshot` JSON).
- **run_sources** (`run_id`, `source_id`, `status`, `step`, `tasks_total`, `tasks_done`, `collected`, `validated`, `approved`, `discarded`, `errors`, `last_error`, `updated_at`).
- **tasks** (`id`, `run_id`, `source_id`, `kind` collect/detail/validate/score, `payload` JSON, `dedupe_key` UNIQUE por run, `status` pending/running/done/failed/skipped, `attempts`, `next_attempt_at`, `error`, `updated_at`) — fila persistente; base da pausa/retomada.
- **run_opportunities** (`run_id`, `opportunity_id`, `source_id`, `rank`, `bucket` main/secondary).

### Vagas (permanente)
- **postings** (`id`, `source_id`, `source_job_id`, `url`, `canonical_url`, `raw` JSON comprimido, `title`, `company`, `location_raw`, `posted_at`, `first_seen_at`, `last_seen_at`, `opportunity_id` FK) — cada aparição de uma vaga numa fonte. UNIQUE(`source_id`, `source_job_id`) e UNIQUE(`canonical_url`).
- **opportunities** (`id`, `title`, `company`, `company_norm`, `title_norm`, `description`, `description_hash`, `simhash`, `city`, `state`, `modality` presencial/híbrido/remoto, `seniority`, `contract`, `salary_min`, `salary_max`, `salary_currency`, `category` (backend/qa/rpa/frontend/…), `requirements` JSON, `posted_at`, `first_found_at`, `official_apply_url`, `best_url`, `activity_state`, `last_validated_at`, `fit_score`, `fit_details` JSON, `reliability_score`, `reliability_details` JSON, `ai_status`, `fingerprint`, `updated_at`).
- **opportunity_links** — derivado de `postings` (view), lista todas as fontes onde a vaga apareceu.
- **opportunities_fts** (FTS5 sobre título, empresa, descrição) — busca no histórico.

### Acompanhamento (permanente)
- **tracking** (`opportunity_id` PK → `opportunities` ON DELETE CASCADE, `status` CHECK `enviar`/`enviada`/`sem_interesse`/`arquivada`, `applied_at` (UTC), `applied_via_source`, `original_url` (link original preservado na candidatura), `followup_url` e `notes` **cifrados com DPAPI** (BLOB), `created_at`, `updated_at`). Sem linha = "nova".
- **status_history** (`id`, `opportunity_id`, `from_status`, `to_status`, `at`, `note`) — data e hora de toda mudança de status (inclui "nova"). Nota: plataforma da candidatura, "Reconsiderada." ou "Republicação de uma vaga que você descartou em DD/MM/AAAA (motivo)".
- **rejection_fingerprints** (`id`, `opportunity_id` → ON DELETE **SET NULL**, `title`, `company`, `fingerprint`, `company_norm`, `title_norm`, `simhash`, `city`, `seniority`, `created_at`) + **rejection_keys** (`rejection_id`, `key` = `ats:…`/`url:…` das aparições). Impede que vaga descartada volte, mesmo republicada com outro ID/link: compara chaves → fingerprint → similaridade na mesma empresa (sem janela de datas). Removido quando o usuário reconsidera. Quando a vaga é excluída o bloqueio fica "órfão" (`opportunity_id` NULL) e continua valendo; se uma republicação for reconhecida, ela "adota" o bloqueio. A tela Candidaturas permite liberar os órfãos.
- **opportunities_fts** (`title`, `company`, `description`; rowid = `opportunities.id`) — busca por texto no histórico, sem acento, por prefixo, todas as palavras.

Exclusão: apaga `opportunity` + `tracking` + `status_history` + `postings` ligados + linha do FTS, **mas grava o bloqueio** em `rejection_fingerprints` se o usuário pedir "não mostrar de novo" (padrão: sim). Recusada enquanto a busca está rodando. Exclusão (individual ou em massa) sempre pede confirmação na UI. "Limpar execução" não toca em nada desta seção.

### Cache e validação
- **http_cache** (`url`, `etag`, `last_modified`, `status`, `body_path`, `fetched_at`, `expires_at`).
- **validations** (`opportunity_id`, `url`, `state`, `evidence` JSON, `checked_at`, `expires_at`) — último resultado por URL (cache).
- **validation_log** (`opportunity_id`, `state`, `checked_at`) — histórico enxuto de mudanças de estado.
- ~~**ai_cache**~~ (criada na 0005 em 08/12, **apagada na 0006 em 12/12/2026** com a remoção da IA; era só cache): `text_hash` (sha256 de modelo + título + descrição), `model`, `result` (JSON da extração), `created_at`. Só dados da vaga; nada do currículo.

### Avisos (0007)
- **notifications** (`id`, `created_at`, `kind` = `empresa_seguida`, `company`, `title`, `body`, `opportunity_ids` JSON, `read_at`) — avisos do sininho. Só dados da vaga e da empresa (nada do currículo). O usuário apaga os lidos pela tela Avisos; "Limpar execução" não toca.
- **notified_opportunities** (`opportunity_id` PK → `opportunities` ON DELETE CASCADE, `notified_at`) — garante que cada vaga avisa uma vez só.

### Marcas do modo assistido e da captura (0008)
- **assisted_opened** (`link_key` PK = `plataforma|cargo|local`, `opened_at`) — links de busca que o usuário abriu; a tela Outras plataformas mostra "✓ aberta" por 7 dias e as marcas mais velhas são apagadas na leitura.
- **capture_ignored** (`id`, `ignored_at`, `title`, `company`, `fingerprint`, `canonical_url`) — vagas ignoradas na janelinha de captura; se a mesma vaga (mesmo link ou empresa|cargo|cidade) for copiada de novo, a janelinha avisa. Só dados da vaga. Não esconde vagas da busca automática.

## Índices principais
`opportunities(fingerprint)`, `opportunities(company_norm, title_norm)`, `opportunities(fit_score)`, `postings(opportunity_id)`, `tasks(run_id, status, source_id)`, `tracking(status)`, `status_history(opportunity_id)`.
