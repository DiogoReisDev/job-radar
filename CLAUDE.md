# CLAUDE.md — Job Radar

Guia de entrada do projeto. **Leia este arquivo inteiro antes de mexer em qualquer coisa.** Detalhes ficam em `docs/`; aqui fica o índice, as regras e o estado atual.

## ▶ ONDE PARAMOS (atualizar ao fim de toda etapa/sessão)

- **Data:** 2026-12-17
- **Etapa 1:** concluída; D1–D9 aprovadas pelo autor.
- **Etapa 2 (fundação): concluída.** Janela, perfil, currículos, preferências, fontes, empresas, .exe.
- **Etapa 3 (motor de busca): concluída.** Cliente HTTP central, contrato de conectores, fila persistente, fontes concorrentes e isoladas, progresso ao vivo (SSE), pausar/continuar/interromper/limpar, recuperação após fechamento. Testado com conectores FICTÍCIOS (`JOBRADAR_DEMO=1`). 57 testes Python + 9 UI (após o perfil real); .exe com teste de fumaça OK; fluxo conferido no navegador interno.
- **Etapa 4 (inteligência de vagas): concluída.** Normalização, deduplicação (inclui histórico), validação de atividade em 5 estados com cache + "Revalidar agora", compatibilidade e confiabilidade com motivos, ranking com 10 por plataforma + fila secundária + descartadas, cache HTTP. Medido com 16 vagas fictícias rotuladas (todas acertam). 99 testes Python + 9 UI; conferido no navegador interno com a busca de demonstração (108 coletadas → 44 únicas → 28 principais). IA opcional adiada para depois da Etapa 6 (ver ROADMAP).
- **Etapa 5 (gestão de candidaturas): concluída.** Ficha da vaga, status com histórico de data e hora, candidatura (plataforma, link original, acompanhamento e observações cifrados), contadores, filtros + busca FTS, exclusão individual/em massa com confirmação e "não mostrar de novo", reconsiderar, republicação de descartada reconhecida. Tela Candidaturas + aba "Já tratadas" na Busca. 114 testes Python + 15 UI; conferido no navegador interno com a demonstração (candidatar, descartar, arquivar e excluir em massa, nova busca reconheceu a excluída como republicação).
- **Etapa 6, item 1 (Greenhouse, Lever e Ashby): concluído.** Primeiras fontes reais, testadas com requisições reais em 07/12 (resultados e quadros em `docs/PLATFORMS.md` → "Integrações em uso"). Tela Empresas com Descobrir/Verificar e sugestões. Na descoberta das 16 empresas iniciais acharam quadro: XP, BTG, Agibank (Greenhouse), Nubank (Ashby), CI&T (Lever); as outras 11 ficam para Gupy/Workday. A busca real revelou nota alta para vagas fora de tecnologia e deduplicação juntando vagas irmãs — ambos corrigidos e reconferidos com as mesmas vagas reais. 154 testes Python + 19 UI; .exe com teste de fumaça OK.
- **Banco real do autor:** migra para a versão 5 (com backup) na próxima abertura. As empresas descobertas no teste foram gravadas só no banco de teste (`%TEMP%\JobRadarDev`); no banco real ele precisa clicar em **Descobrir** (ou adicionar as sugestões) na tela Empresas.
- **Currículo (D8): importado** em 07/12 para o banco real (`%LOCALAPPDATA%\JobRadar`, cifrado com DPAPI; nada no repositório). Formação ganhou os estados `a_iniciar` e `nao_concluido`. **Pendente do autor:** níveis das 25 tecnologias (todos ficaram "básico"; ele ajusta na tela Currículos). Contratos e estágio decididos (ver §21). Palavras-chave extras agora entram na busca (com sinônimos) — feito em 07/12.
- **Etapa 6, itens 2–4: concluídos (07/12).** Gupy investigada: sem API pública e os Termos proíbem agregar/copiar → **modo assistido**. GitHub integrado (5 repositórios ativos; busca real 48 → 41 únicas; cota sem token tratada). Modo assistido pronto: tela **Outras plataformas** com links de busca conferidos (LinkedIn só no formato — pediu login no teste) e **Importar vaga**, que procura a versão oficial no quadro Greenhouse/Lever/Ashby da empresa (teste real com vaga da XP OK). 188 testes Python + 24 UI.
- **O autor disse em 07/12: "pode seguir sem ficar perguntando, depois eu avalio"** — seguir os itens da Etapa 6 em ordem, testando e commitando cada um, e resumir no fim.
- **Etapa 6, item 5: concluído (07/12).** Termos lidos das 6 plataformas. **Automáticas:** Programathor (38 vagas reais), Nube (25 estágios de TI) e CIEE (55 estágios de Informática), testadas com requisições reais e pela busca do app (118 únicas, sem junção indevida). **Assistidas pelos Termos:** Trampos, Coodesh e Cia de Estágios (links conferidos). Classificador calibrado com as vitrines (suporte técnico saiu da lista principal). 205 testes Python + 25 UI.
- **Etapa 6, item 6 (em andamento, 08/12):** Himalayas integrado (vagas remotas abertas ao Brasil; API liberada pelos Termos; 38 vagas reais em 23 requisições; validação conferida). Busca completa pelo app com o Himalayas: 38 únicas → 10 na lista principal. Remotive descartado (14 vagas na API grátis). **Workday não integrado:** Accenture, PwC e Santander respondem com desafio do Cloudflare (429 `cf-mitigated: challenge`) — seria contornar proteção; vagas via Importar vaga. 212 testes Python + 25 UI.
- **Buscador D4 (08/12): implementado, testado só com rede simulada** (`connectors/search_discovery.py`). Falta o autor criar a chave da Brave Search API e pôr `SEARCH_API_KEY` no `.env`; sem chave a fonte não aparece. Teste real pendente. 218 testes Python + 25 UI.
- **Item 7 (IA opcional, 08/12): feito e REMOVIDO em 12/12 a pedido do autor (ver abaixo).** Era: Ficha da vaga → "Analisar com IA": envia só o texto da vaga (SDK `anthropic`, `claude-opus-5-5`), completa nível/contrato/anos/tecnologias que as regras não acharam, cache em `ai_cache` (migração 0005). 223 testes Python + 28 UI.
- **Etapa 7 (testes e distribuição): concluída (08/12)** — o autor aprovou começar sem os testes reais. Instalador Inno Setup por usuário (`dist\JobRadar-Setup-0.1.0.exe`, 23 MB), ícone, versão 0.1.0, checagem do WebView2, `docs/INSTALL.md`. Teste no usuário do autor (sem Sandbox no Windows Home): instalar → abrir com PATH limpo e pasta de TESTE → atualizar por cima → desinstalar, tudo OK e banco real intocado; o app foi desinstalado no fim. Inno Setup 6.7.3 instalado no PC dele (winget, autorizado). Não verificado: aviso de WebView2 ausente e telas interativas do instalador.
- **12/12: app instalado de verdade no usuário do autor** (0.1.0, atalhos no menu Iniciar e na área de trabalho). Ainda não foi aberto com o banco real (migra para a v5 com backup na 1ª abertura). Pendente do autor: níveis das tecnologias (Currículos), **Descobrir** (Empresas) e (opcional) o `.env` com a chave do buscador.
- **12/12: IA removida (v0.1.1).** O autor não quer custo nem app pesado no início: nota só por regras locais (sempre foi). Saíram `ai/`, rota, painel, opção `use_ai`, dependência `anthropic`; migração 0006 apaga `ai_cache`. Código antigo no Git (19a8a35). 218 testes Python + 25 UI. Instalador 0.1.1 reinstalado por cima.
- **12/12: v0.2.0 (pedidos do autor).** Importar currículo de arquivo (PDF/docx/odt/txt → versão nova para revisar; `settings/resume_import.py`, `pypdf`), explicações em Perfil/Preferências/Empresas ("Ativa" → **Seguir**), **sininho 🔔 + tela Avisos** (vagas compatíveis de empresas seguidas, ao fim de cada busca; `intel/alerts.py`, `db/notify_repo.py`, migração 0007) e **busca automática** a cada N horas com o app aberto (`auto_search_hours`, padrão 12). 248 testes Python + 29 UI; conferido no navegador interno com dados de TESTE. Instalador 0.2.0 reinstalado por cima no PC dele (12/12).
- **12/12: v0.2.1.** Grau "Graduação" (genérico) na formação, padrão das novas; Bacharelado/Tecnólogo/Licenciatura rotulados como tipos de graduação. Nota não muda (usa só a situação). 249 testes Python + 29 UI. Instalada por cima no PC dele.
- **12/12: v0.3.0.** **Modo captura** (telinha sempre por cima: o usuário copia a vaga com Ctrl+A/Ctrl+C e vê a nota; Ctrl+L/Ctrl+C traz o link; nada salvo sem clicar em Salvar; `capture/`, `api/capture.py`, `CaptureWindow.tsx`). **Perfil novo em branco** com guia (seção vazia = sem preferência; regras v5) e sugestões de cargos; o perfil já salvo do autor não muda. **Publicado no GitHub (público):** github.com/DiogoReisDev/job-radar, histórico novo, licença MIT, docs sem dados pessoais. 258 testes Python + 33 UI. Instalada por cima no PC dele.
- **12/12: v0.3.1.** Outras plataformas: um link por cargo com escolha de local (LinkedIn/Indeed com raio), 8 cargos + "Mostrar todos", marca "✓ aberta" por 7 dias; Ignorar da captura lembra a vaga e avisa se voltar; captura acha a vaga aberta na página de busca (lista + detalhe). Migração 0008. 261 testes Python + 35 UI. Instalada por cima no PC dele e publicada no GitHub.
- **12/12: vídeo de apresentação feito (fora do repositório):** `%USERPROFILE%\Desktop\job-radar-video` (`entrega/`: vídeo 1:26 com voz-guia do Windows, versão só com música, roteiro com marcações, texto do LinkedIn, capa; `tools/` refaz tudo: capturar.py, tts.ps1, timeline.py, musica.py, render.py). Telas em modo demonstração [TESTE] + site de vagas fictício; música gerada por código. Pendente do autor: gravar a narração (ou voz de IA) e, se quiser, mandar para eu reencaixar. **Versão pessoal** (pedido dele: tom de conversa com a rede do LinkedIn, 1ª pessoa, 1:38) em `entrega/pessoal/` (`JR_VAR=pessoal` nos scripts; roteiro em `tools/roteiro_pessoal.json`, voz-guia masculina Daniel via `tools/tts_daniel.ps1`). A versão "anúncio" fica guardada para um vídeo maior depois. Trilha da versão pessoal: **pop animado** (escolha dele, `tools/musica2.py pop`, mais baixa a pedido: `tools/final_pessoal.py`); lo-fi e acústico ficaram em `entrega/pessoal/musicas/`. **Narração dele (ElevenLabs, voz clonada) sincronizada em 12/12:** `entrega/pessoal/JobRadar-pessoal (sua voz).mp4` (1:40); refazer: `tools/cortar_voz.py` (corta o mp3 nas 29 frases; conferir os cortes do começo) → `JR_VAR=pessoal JR_AUD=pessoal_eleven` timeline.py, render.py, musica2.py pop, final_pessoal.py.
- **17/12: atenção, existem DOIS bancos.** O app do Claude enxerga uma cópia própria de `%LOCALAPPDATA%\JobRadar` (parada em 07/12, v1); o banco que o app instalado usa só aparece por um processo fora dele (painel Terminal, `run_in_terminal`). O currículo importado em 07/12 foi para a cópia; o autor importou o dele pelo app em 12/12. Em 17/12 foi criada uma versão nova e principal do currículo no banco certo (backup antes, versão antiga mantida). Problema visto: a importação de arquivo trocou empresa e cargo, juntou todos os projetos em um e quebrou os cursos em pedaços (corrigido na v0.4.0).
- **17/12: v0.4.0.** Vários currículos com **arquivo para enviar** (`<dados>/curriculos`, sem cifra; `settings/resume_files.py`, `core/shell.py`) e **indicação de qual enviar** na lista, na ficha e na captura (`intel/resume_pick.py`, `components/ResumePick.tsx`; regras em SCORING §2.1; não muda a nota). Campos Foco e Idioma do arquivo; migração 0009; importador de currículo corrigido (os defeitos citados acima); "Estágio em Dados" reconhecido (regras v6). 286 testes Python + 41 UI. Instalada por cima no PC dele em 17/12, com 4 currículos cadastrados; indicação conferida nas 210 vagas reais do banco dele. Falta abrir o app instalado com o banco real. Enviada ao GitHub em 17/12 (falta o autor criar o Release).
- **Próximo passo:** o autor pôr `SEARCH_API_KEY` (Brave, opcional, crédito grátis mensal) no `.env` → teste real do buscador e registrar em PLATFORMS. Melhorar a extração = ampliar regras/dicionários com exemplos reais em que a regra errou. Para usar o app: rodar o instalador (`docs/INSTALL.md`).

## Ao iniciar uma sessão nova
1. Ler este arquivo e o bloco ONDE PARAMOS.
2. Ler o doc de `docs/` ligado à tarefa (tabela abaixo).
3. `git log --oneline -15` e `git status` para ver o estado real.
4. **Conferir no código e nos testes** — não confiar só na documentação para dizer que algo está pronto.
5. Continuar do ponto certo, sem reconstruir o que já existe.

| Assunto | Documento |
|---|---|
| Arquitetura, stack, concorrência, pausa/retomada, IA, segurança | `docs/ARCHITECTURE.md` |
| Tabelas, migrações, o que é permanente × temporário | `docs/DATABASE.md` |
| Fontes, modo de cada uma, validação de atividade, deduplicação | `docs/PLATFORMS.md` |
| Notas de compatibilidade e confiabilidade, ordenação | `docs/SCORING.md` |
| Etapas e checklist | `docs/ROADMAP.md` |
| Instalar, atualizar, desinstalar, gerar o instalador | `docs/INSTALL.md` |
| Histórico de mudanças | `docs/CHANGELOG.md` |

---

## 1. Nome e objetivo
**Job Radar** — app desktop Windows, de uso pessoal, que busca vagas em várias fontes, descarta as expiradas/duplicadas/incompatíveis, dá duas notas separadas (compatibilidade com o perfil e confiabilidade do anúncio), ordena e organiza o processo de candidatura. Foco: estágio/júnior em backend, software, Python, QA, RPA/automação e frontend (só estágio), em Barueri/Osasco/São Paulo, remoto Brasil ou híbrido compatível.

## 2. Funcionalidades (alvo)
Busca concorrente multi-fonte com progresso por fonte · pausar/continuar/interromper/limpar com persistência · deduplicação entre fontes e contra o histórico · validação de atividade em 5 estados com cache · compatibilidade 0–100 e confiabilidade 0–100 com motivos · máx. 10 por plataforma + fila secundária · ficha da vaga · status (enviar / enviada / sem interesse / arquivada) com data e hora · links de acompanhamento e observações · contadores e filtros · exclusão individual e em massa · perfil e currículos editáveis · fontes ativáveis.

## 3. Stack (proposta — D1)
Python 3.13 (asyncio, httpx, selectolax, rapidfuzz, pydantic, FastAPI) + SQLite (WAL, FTS5) + UI React/TypeScript/Vite dentro de janela **pywebview (WebView2)** + PyInstaller/Inno Setup. Justificativa e alternativas (Tauri, Electron, PySide6): `docs/ARCHITECTURE.md §2`.

## 4. Arquitetura geral
Processo único: janela → API local (127.0.0.1 + token, SSE para progresso) → núcleo Python independente da UI → SQLite. Todo acesso de rede passa por um cliente HTTP central (limite por host, robots.txt, cache). Diagrama: `docs/ARCHITECTURE.md §1`.

## 5. Estrutura de pastas
✅ = existe · ⏳ = planejado
```
job-radar/
├─ CLAUDE.md  .gitignore  .env.example
├─ docs/                      documentação (este índice aponta para cá)
├─ engine/                    núcleo Python (venv em engine/.venv, não versionado)
│  ├─ pyproject.toml          ✅ dependências, pytest, ruff
│  ├─ src/job_radar/
│  │  ├─ __main__.py          ✅ CLI: abrir app, --smoke-test, serve, info
│  │  ├─ app.py               ✅ bootstrap (pastas, .env, logs, banco, seed) + API em thread + janela pywebview
│  │  ├─ core/                ✅ paths, config (.env), logging_setup (filtro de dados pessoais), crypto (DPAPI), shell (abrir a pasta no Explorador)
│  │  ├─ db/                  ✅ connection, migrate (backup + transação), repositories (configuração), run_repo (execução),
│  │  │                          intel_repo (oportunidades, caches, índice FTS), tracking_repo (candidaturas, bloqueios), notify_repo (avisos), assisted_repo (buscas abertas, vagas ignoradas na captura), migrations/0001…0009
│  │  ├─ settings/            ✅ models (pydantic), defaults (fontes/empresas iniciais), service (ConfigService), resume_import (ler currículo de arquivo), resume_files (PDF/Word para enviar)
│  │  ├─ api/                 ✅ server.py (rotas + token), search.py (busca + SSE), tracking.py (ficha, status, candidaturas), assisted.py, capture.py (modo captura)
│  │  ├─ net/                 ✅ http.py (limite por site, robots, novas tentativas, bloqueio, cache ETag), errors.py
│  │  ├─ pipeline/            ✅ engine.py (SearchEngine: fila, concorrência, pausa/retomada/interrupção)
│  │  ├─ connectors/          ✅ base.py (contrato), queries.py (termos de busca), registry.py, demo.py (FICTÍCIOS),
│  │  │                          ats.py (Greenhouse/Lever/Ashby), github.py (repositórios de vagas), programathor.py, nube.py, ciee.py, himalayas.py, search_discovery.py (buscador D4),
│  │  │                          discovery.py (achar/verificar quadros)
│  │  ├─ capture/             ✅ clipboard.py (área de transferência via ctypes), parse.py (cargo/empresa/local do texto copiado), service.py (CaptureService: analisa sem gravar, salva no clique)
│  │  ├─ assisted/            ✅ links.py (links de busca das plataformas assistidas), importer.py (Importar vaga + versão oficial)
│  │  ├─ intel/               ✅ keywords, normalize, dedupe, classify, fit, reliability, liveness, ranking, service (IntelService), alerts (avisos de empresas seguidas), resume_pick (qual currículo enviar)
│  │  └─ tracking/            ✅ models (entradas da API), service (TrackingService: status, candidatura, contadores, filtros, exclusão, bloqueios)
│  └─ tests/                  ✅ unit/, integration/, data/vagas_rotuladas.json (dados TESTE)
├─ ui/                        ✅ React 19 + TS + Vite 8
│  └─ src/  api/ (client, types) · components/ (fields, ListEditor, SaveBar, useEditable) · pages/ (+ Opportunities.tsx, ApplicationsPage.tsx, AssistedPage.tsx, NotificationsPage.tsx, CaptureWindow.tsx) · onboarding.tsx (guia de primeiro uso) · openCapture.ts · components/OpportunitySheet.tsx (ficha) · labels.ts · unsaved.ts
└─ packaging/                 ✅ launcher.py, build.ps1 (PyInstaller onedir + -Installer), JobRadar.iss (Inno Setup), make_icon.py + jobradar.ico/png
```

## 6. Responsabilidade dos módulos
- `settings/` cuida de perfil, currículos (cifrados), preferências, fontes e empresas. `api/` nunca acessa `db/` direto: sempre via `ConfigService`.
- Tipos da UI (`ui/src/api/types.ts`) espelham `settings/models.py` e `tracking/models.py` — **mudou um, muda o outro**.
- `connectors/` só sabe falar com a sua fonte e devolver `Posting`s; não pontua, não deduplica, não grava.
- `pipeline/` decide **quando** cada coisa roda; `intel/` decide **o que** a vaga é; `tracking/` guarda as decisões do usuário; `db/` é o único que toca SQL; `api/` só traduz HTTP ↔ núcleo; `ui/` só exibe e envia comandos.

## 7. Fluxo
Implementado: coleta → (no mesmo worker) normalizar → deduplicar → notas → tarefa `validate` só para quem pode ir à lista principal → ranking calculado na consulta. Detalhe em `docs/ARCHITECTURE.md §3` ("Como ficou implementado").
Iniciar → run + estado por fonte → tarefas `collect` → `detail` → normalizar → deduplicar → `validate` → `score` → ranking (≤10/plataforma, resto na fila secundária) → UI via SSE. Detalhe: `docs/ARCHITECTURE.md §3`.

## 8. Modelo de dados
Configuração (`settings`, `profile`, `resume_versions`, `sources`, `company_boards`), execução temporária (`runs`, `run_sources`, `tasks`, `run_opportunities`), permanente (`postings`, `opportunities`, `tracking`, `status_history`, `rejection_fingerprints`), cache (`http_cache`, `validations`), avisos (`notifications`, `notified_opportunities`). Detalhe: `docs/DATABASE.md`.

## 9. Conectores implementados
- **Reais:** Greenhouse, Lever e Ashby (`connectors/ats.py`, APIs públicas de vagas, desde 07/12/2026). Cada um busca os quadros das empresas ativas com aquele ATS e o identificador preenchido (tela Empresas). GitHub (`connectors/github.py`, API oficial, repositórios em `REPOS`). Programathor (`programathor.py`, páginas públicas + JobPosting), Nube (`nube.py`, JSON do painel público, só estágio de TI) e CIEE (`ciee.py`, vitrine pública, área Informática). Himalayas (`himalayas.py`, API pública, remotas abertas ao Brasil). Buscador D4 (`search_discovery.py`, Brave Search API → quadros novos de ATS; só com `SEARCH_API_KEY`; **sem teste real ainda**).
- **Modo assistido (não é conector):** `assisted/links.py` e `assisted/importer.py` para LinkedIn, Gupy, Indeed, Vagas.com, Catho, InfoJobs, GeekHunter, Remotar, Trampos, Coodesh e Cia de Estágios — o app não acessa essas plataformas. A tabela `sources` lista as 18 fontes previstas para ativar/desativar na tela Fontes.
- **Fictícios (`connectors/demo.py`):** só com `JOBRADAR_DEMO=1`. Simulam fonte rápida, sem total conhecido, lenta, com falha e bloqueada. Vagas com título "[TESTE]", domínio `.invalid`, `is_test=1`, sem rede.
- **Como adicionar uma fonte:** criar `connectors/<fonte>.py` com uma classe `Connector` (`build_queries` + `collect`), usar só o `HttpClient` recebido, registrar em `registry._real_connectors()` e marcar `implemented=1` no seed. Um conector real só é usado se a fonte estiver ativa na tela Fontes.

## 10. Fontes pendentes
Automáticas pendentes: teste real do buscador D4 (falta chave). Workday descartado (desafio anti-robô). Modo proposto por fonte (auto / assistido / manual) e evidências: `docs/PLATFORMS.md`.

## 11. Coleta e validação
APIs públicas e páginas permitidas primeiro; LinkedIn, Indeed, GeekHunter, Catho, Vagas.com e InfoJobs em **modo assistido** (o app não acessa; gera links e importa vaga colada) até haver forma autorizada. Validação em 5 estados por evidências, nunca "abriu = ativa". Detalhe: `docs/PLATFORMS.md`.

## 12. Compatibilidade e pontuação
Bloqueios → classificador de atividade principal (penaliza infra/suporte/DevOps como trabalho principal) → 8 componentes ponderados → faixas 85/70/55. Confiabilidade é nota separada. Detalhe: `docs/SCORING.md`.

## 13. Deduplicação
ID → URL canônica → fingerprint (empresa|título|cidade) → similaridade (título + simhash + data); na dúvida, não juntar. Compara também com o histórico e descartadas. Detalhe: `docs/PLATFORMS.md §Deduplicação`.

## 14. Cache
Implementado: `http_cache` (ETag/Last-Modified, corpo comprimido ≤ 2 MB, apagado após 7 dias) e `validations` (por URL, TTL por estado). Limpos na abertura do app.
HTTP (ETag/Last-Modified), validação por URL com TTL por estado (24 h / 12 h / 6 h / 7 d). Cache ≠ histórico permanente.

## 15. Pausa e retomada (implementado)
- Fila `tasks` no SQLite; cada tarefa = (fonte, consulta, página), chave única `fonte|consulta|página` por execução. Concluir tarefa, gravar vagas e enfileirar a próxima página acontecem numa transação.
- **Pausar:** para de pegar tarefas; as em andamento têm `pause_grace_s` (5 s) para terminar, depois são canceladas e voltam para `pending`. Run = `paused`, fontes não terminadas = `pausada`.
- **Continuar:** usa as preferências salvas na execução e relê `pending`; fontes já terminadas não rodam de novo.
- **Fechar o app:** `engine.shutdown()` pausa a busca. **Queda abrupta:** ao abrir, `recover_interrupted` transforma `running` em `paused`.
- **Interromper:** cancela tudo, tarefas pendentes viram `skipped`, run = `stopped` (não pode continuar; resultados ficam).
- **Limpar execução:** só com a busca parada; apaga run/run_sources/tasks/run_postings. A tabela `postings` (histórico) fica.
- **Falhas:** bloqueio (401/403/CAPTCHA/robots) encerra a fonte na hora; 3 falhas seguidas encerram a fonte com `erro`; demais fontes continuam.
- **Progresso:** porcentagem só quando a fonte informa o total de páginas; senão mostra "N consultas processadas · total desconhecido". Geral = fontes terminadas / total.

## 16. Configurações e variáveis de ambiente
Preferências e perfil ficam no banco (editáveis pela tela). Chaves opcionais no `.env` (modelo em `.env.example`): `GITHUB_TOKEN`, `SEARCH_API_PROVIDER`, `SEARCH_API_KEY`, `JOBRADAR_DATA_DIR`, `JOBRADAR_LOG_LEVEL`. Dados em `%LOCALAPPDATA%\JobRadar\`.

## 17. Como executar
Primeira vez (na raiz do repositório):
```
cd engine; python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
cd ..\ui; npm install; npm run build
```
- **App completo:** `engine\.venv\Scripts\python -m job_radar` (precisa de `ui/dist` compilado).
- **Desenvolver a UI no navegador:** `python -m job_radar serve` (porta 8765, token `dev-token`) + `npm run dev` em `ui/` (porta 5173, proxy `/api`). No Claude Code há as configurações `jobradar-api` e `jobradar-ui` em `%USERPROFILE%\.claude\launch.json`, que usam a pasta de dados de teste `%TEMP%\JobRadarDev`.
- **Info:** `python -m job_radar info` (pastas e versão do banco, sem dados pessoais).
- **Modo demonstração:** `JOBRADAR_DEMO=1` liga as fontes fictícias [TESTE] (a configuração `jobradar-api` do launch.json já liga). Nunca usar em uso real.

## 18. Como testar
- Python: `cd engine; .venv\Scripts\python -m pytest -q` e `.venv\Scripts\ruff check src tests`.
- UI: `cd ui; npx tsc -b; npm test`.
- Rede sempre simulada nos testes; dados fictícios marcados como TESTE. Os testes de DPAPI rodam de verdade (só Windows).

## 19. Como gerar o executável
`powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SmokeTest -Installer` → `dist\JobRadar\JobRadar.exe` (~47 MB, pasta onedir) e `dist\JobRadar-Setup-X.Y.Z.exe` (precisa do Inno Setup 6). `-SmokeTest` abre o .exe com pasta de dados temporária, espera a interface avisar que carregou e fecha (código 0 = ok). Versão: `engine/src/job_radar/__init__.py`. Instalar/atualizar/desinstalar: `docs/INSTALL.md`.

## 20. Problemas conhecidos
- Nota calibrada com a primeira busca real (07/12/2026); seguir calibrando a cada fonte nova (ex.: título "backend" com descrição de QA vira QA, porque as responsabilidades pesam).
- O limite de 10 da lista principal é por plataforma: as empresas no Greenhouse dividem as mesmas 10 vagas (o resto vai para a fila secundária).
- Quadros de ATS trazem vagas de todas as áreas; a maioria cai na fila secundária como "Outra área" (esperado).
- Uma empresa pode usar um ATS para parte das vagas e outro para o resto; a descoberta para no primeiro quadro com vagas.
- Vaga republicada reconhecida automaticamente aparece em "Já tratadas" com o motivo genérico "Você marcou: não tenho interesse."; o detalhe ("Republicação de… em DD/MM") fica no histórico de status da ficha.
- Excluir vagas é recusado enquanto uma busca está rodando (evita conflito com a gravação).
- Gupy: sem API pública (o portal usa API interna) e Termos proíbem agregar/copiar → modo assistido (07/12/2026).
- GitHub sem token: 60 consultas/hora por IP (a busca usa ~6). Se acabar, a fonte termina com "cota acabou, libera às HH:MM".
- LinkedIn: formato do link de busca não conferido com resultados (o site pediu login/429 ao navegador de teste).
- Issue do GitHub com várias vagas ("13 vagas internacionais") vira uma vaga só.
- Nube e CIEE não informam cargo: o título é "Estágio em <área> (cód. N)"; o Nube esconde a empresa na maioria das vagas (confiabilidade mais baixa) e o CIEE não informa data de publicação.
- Nube usa endereços JSON não documentados do próprio portal; se o formato mudar, a fonte termina com erro. Código de vaga inexistente responde HTTP 500 → "não confirmada".
- Programathor: quase todas as vagas são PJ ou Pleno/Sênior (poucas entram na lista principal).
- Himalayas: só a 1ª página (20 vagas) de cada termo, porque o robots.txt bloqueia a paginação; validação de vaga de empresa com mais de 20 vagas pode ficar "não confirmada".
- WebView2 precisa estar presente (vem no Windows 10/11 atualizado); o instalador checa e oferece a página oficial (caminho "ausente" não testado).
- Instalador sem assinatura digital: o SmartScreen pode avisar na primeira execução ("Mais informações → Executar assim mesmo").
- Abrir o app leva ~8–10 s (descompactar o Python empacotado + subir a API).
- Dados cifrados com DPAPI só abrem no mesmo usuário do Windows. Trocar de máquina/usuário = recadastrar o perfil (exportação fica para depois, se precisar).
- Aviso do Starlette nos testes ("use httpx2") — inofensivo por enquanto.
- Ao sair do modo demonstração, execuções antigas de fontes [TESTE] continuam no histórico até serem limpas; as vagas [TESTE] ficam em `postings` com `is_test=1` (a Etapa 4 deve ignorá-las fora do modo demonstração).
- Com concorrência 2, quando uma fonte é bloqueada a outra tarefa que já estava em andamento ainda conclui a requisição (no máximo 1 requisição extra).

## 21. Decisões técnicas
**Aprovadas pelo autor em 2026-12-07 (todas, sem ajustes):**
- **D1** Stack: Python + pywebview/WebView2 + React/TS + SQLite (alternativas: Tauri+sidecar, PySide6).
- **D2** Pasta do projeto: `%USERPROFILE%\Desktop\job-radar`.
- **D3** Modo assistido (sem automação) para LinkedIn, Indeed, GeekHunter, Catho, Vagas.com, InfoJobs.
- **D4** Usar uma API de buscador oficial (chave própria) para descobrir vagas/quadros de ATS.
- **D5** IA opcional via Claude; só o texto da vaga vai para a IA, nunca o currículo. → **Revista em 12/12/2026: IA removida** (custo zero; nota só por regras).
- **D6** Cifrar perfil/currículo no disco com DPAPI do Windows.
- **D7** Vaga em várias fontes conta no limite de 10 da plataforma do melhor link.
- **D8** Currículo: o autor fornece (arquivo ou texto) e eu monto o perfil inicial na Etapa 2, fora do repositório.
- **D9** Git só local; nada de remoto sem pedido explícito. → **Revista em 12/12/2026:** repositório público em github.com/DiogoReisDev/job-radar, por decisão do autor (histórico novo, e-mail privado do GitHub, licença MIT).

**Decisões do autor sobre o perfil (07/12/2026):**
- Palavras-chave extras (`positive_keywords`, tela Perfil → Busca): entram na busca como "Estágio X" / "X Júnior" (conforme as senioridades marcadas) e somam pontos; sinônimos comuns são unificados. Não contam como competência — só o currículo conta. A tela mostra a prévia dos termos e as tecnologias que já vêm do currículo principal.
- Contratos: estágio, CLT e trainee (sem PJ/temporário por ora).
- Estágio: buscar normalmente mesmo que o curso ainda não tenha começado; não penalizar.

**Decisões de implementação (Etapa 4):**
- Análise (normalizar/deduplicar/pontuar) no mesmo worker da coleta, logo após gravar a página; validação como tarefa `validate` na fila da mesma fonte.
- Validar só vagas que podem ir à lista principal (economia de requisições); as outras ficam "não verificada".
- Ranking calculado na consulta (não gravado); notas recalculadas quando perfil/currículo/preferências mudam.
- Tetos de nota para atividade evitada (infra/suporte/DevOps → 40), frontend fora de estágio (50) e vaga fora de tecnologia (30); PJ/temporário não marcados bloqueiam. Ver `docs/SCORING.md`.
- `opportunities` não é cifrada; por isso os motivos não citam dados pessoais.
- IA opcional adiada para depois da Etapa 6 → feita no item 7 como análise **sob pedido** na ficha (não na busca: custo e tempo por vaga); só completa o que as regras não acharam. **Removida em 12/12/2026** a pedido do autor (custo zero, app enxuto); voltar = histórico do Git (19a8a35).

**Decisões de implementação (Etapa 6):**
- ATS por quadro da empresa (não há busca geral nessas APIs): a lista de empresas é o que define a cobertura.
- Filtro de local já na coleta: vaga claramente fora do Brasil não é gravada (os quadros são globais).
- Estar na listagem oficial confirma a vaga como ativa; validação extra só no "Revalidar".
- Exceção de robots.txt só para API pública documentada pela própria plataforma (`OFFICIAL_PUBLIC_API_HOSTS`, hoje só a Ashby, cujo robots responde 401).
- Descoberta grava sozinha só quando o identificador é o nome inteiro da empresa; o resto vira sugestão para conferir.
- Regras de nota com versão (`fit.RULES_VERSION`): mudar as regras recalcula as notas gravadas na leitura seguinte.
- Deduplicação por semelhança exige as mesmas palavras no título e o mesmo local; na dúvida, duas linhas.

- Gupy em modo assistido pelos Termos de Uso (robots.txt liberar não basta).
- Modo assistido nunca faz requisição à plataforma — nem "Revalidar". "Importar vaga" usa só o texto colado e, se a empresa tiver quadro de ATS, a API oficial do quadro.
- Cota de API esgotada (`RateLimited`) é diferente de bloqueio: a fonte termina com o horário de liberação.
- GitHub: só issues dos últimos 60 dias; repositórios parados ficam fora da lista.
- Workday fora (08/12/2026): desafio anti-robô do Cloudflare no endpoint JSON; 429 com desafio = bloqueio no cliente HTTP.
- Trampos, Coodesh e Cia de Estágios em modo assistido pelos Termos (robô/crawler, bots sem autorização, uso do conteúdo em outras plataformas).
- Nube: aprendiz fica fora (contrato de aprendizagem, fora dos contratos do perfil); CIEE: só as áreas "Informática" (superior e técnico), únicas de tecnologia na lista de áreas do CIEE.
- Título com "(cód. N)" nas vitrines (Nube/CIEE) para não juntar vagas diferentes da mesma área e empresa.

**Decisões de implementação (v0.2.0, 12/12/2026):**
- Importar currículo cria sempre uma versão nova (nunca sobrescreve a principal) e só preenche o que está escrito; nível de tecnologia só quando escrito ao lado do item, senão "Básico".
- Avisos só para empresas seguidas (a lista da tela Empresas), um por empresa por busca, cada vaga uma vez; casamento por nome normalizado de qualquer fonte.
- Busca automática só com o app aberto (sem serviço/tarefa agendada), só depois da 1ª busca manual e nunca por cima de busca pausada.

**Decisões (v0.3.0, 12/12/2026):**
- Modo captura em vez de extensão de navegador, captura de tela ou robô "humanizado": o autor perguntou por todos; robô com login/disfarce foi recusado (contorna proteção, risco de banir a conta, guarda senha); extensão e captura de tela caem no "qualquer outro meio" do contrato do LinkedIn. Copiar com o teclado é uso pessoal.
- Telinha nunca salva sozinha (pedido do autor: não poluir o app com vaga que não serve).
- Outras plataformas: um link por cargo com o local escolhido uma vez (não cargo × cidade); cada link é uma busca (lista de vagas), então Ignorar uma vaga não apaga a busca: a vaga é lembrada à parte (`capture_ignored`).
- Perfil padrão em branco para o app poder ser usado por outras pessoas; seção vazia = sem preferência (não "recusa tudo"). Preferências mantêm os padrões.
- Publicado no GitHub público por decisão do autor: o GitHub recebeu um histórico novo (um commit inicial) com documentos sem dados pessoais; o histórico completo ficou só no PC (ramo `historico-completo`). Commits com o e-mail privado do GitHub. Licença MIT.

**Decisões (v0.4.0, 17/12/2026):**
- Arquivo de currículo sem cifra por decisão de uso (o autor quer pegar o arquivo e anexar); o resto segue cifrado.
- Só currículo com arquivo entra na indicação; versões antigas sem arquivo não atrapalham.
- A indicação não muda a nota: a nota diz se a vaga combina com a pessoa; a indicação diz qual papel mandar.
- Indicação calculada na leitura, nunca gravada: trocar foco ou arquivo vale na hora, sem recalcular vagas.

**Decisões de implementação (Etapa 5):**
- Sem linha em `tracking` = "nova"; "nova" também é o "reconsiderar" (apaga o acompanhamento, mantém o histórico de status, libera o bloqueio).
- "Enviar candidatura" continua na lista principal com selo; enviada/sem interesse/arquivada saem das listas da busca (aba "Já tratadas") e não são validadas (economia de requisições).
- Bloqueio de "não mostrar de novo" sem janela de datas; vale até o usuário reconsiderar ou liberar.
- Observações e link de acompanhamento cifrados com DPAPI; `original_url` guarda o link no momento da candidatura.
- Data da candidatura digitada no horário local e gravada em UTC; não aceita data futura.
- Busca por texto via FTS5 sem conteúdo próprio (o texto já está em `opportunities`), mantida pelo app.

**Decisões de implementação (Etapa 2):**
- Migração 0001 cria só as tabelas de configuração; tabelas de execução e de vagas entram em migrações próprias nas Etapas 3–4 (cada etapa cria o que usa).
- Uma conexão SQLite com lock (volume pequeno); revisar na Etapa 3 se a concorrência pedir.
- Token da API chega à UI pela ponte do pywebview (`get_token`), nunca pela URL nem embutido no HTML.
- Salvamento explícito (botão Salvar + "Salvo às HH:MM"), com aviso ao sair da tela com alterações pendentes. Fontes salvam na hora ao marcar/desmarcar.
- Seed das fontes atualiza nome/modo/nota a cada abertura, mas nunca a escolha `enabled` do usuário; empresas só são semeadas com a lista vazia.

**Decisões de implementação (Etapa 3):**
- Motor em thread própria com event loop asyncio; API chama métodos síncronos (`run_coroutine_threadsafe`).
- Progresso chega à UI por SSE (`/api/search/events?token=`): o motor incrementa um contador de versão e o SSE manda o snapshot (lido do banco) quando ele muda, verificando a cada 0,3 s. O token vai na query só nessa rota, porque `EventSource` não envia cabeçalhos.
- `postings` (vagas vistas) é permanente desde já; `run_postings` liga vagas à execução. Na Etapa 4 entram `opportunities` (vaga deduplicada) e o vínculo com `postings`.
- Cache HTTP (ETag) adiado para a Etapa 4, junto com o cache de validação, onde é de fato usado.
- Retentativas ficam no `HttpClient` (3 tentativas, espera 1 s/2 s, respeita Retry-After até 60 s); a tarefa em si não é refeita.

## 22. Concluído
- Etapa 1: análise, pesquisa de fontes, arquitetura e documentação.
- Etapa 2: fundação — pastas de dados, .env, logs com filtro de dados pessoais, DPAPI, SQLite com migrações e backup, ConfigService, API com token, janela pywebview, telas de Perfil/Currículos/Preferências/Fontes/Empresas, build PyInstaller + teste de fumaça.
- Perfil real (D8): currículo importado no banco local cifrado; palavras-chave extras na busca com sinônimos (`intel/keywords.py`, `connectors/queries.py`, `POST /api/profile/search-terms` para a prévia).
- Etapa 4: inteligência de vagas — ver ONDE PARAMOS e `docs/CHANGELOG.md`.
- Etapa 5: gestão de candidaturas — ver ONDE PARAMOS e `docs/CHANGELOG.md`.
- Etapa 6, item 1: Greenhouse, Lever e Ashby + descoberta de quadros + calibragem com vagas reais — ver `docs/PLATFORMS.md` e `docs/CHANGELOG.md`.
- Etapa 6, itens 2–4: Gupy (→ assistido), GitHub, modo assistido (links + Importar vaga) — ver `docs/PLATFORMS.md`.
- Etapa 6, item 5: Programathor, Nube, CIEE (automáticos); Trampos, Coodesh, Cia de Estágios (assistidos) — ver `docs/PLATFORMS.md`.
- Etapa 7: testes e distribuição — instalador Inno Setup, ícone, versão, teste de instalação, `docs/INSTALL.md`.
- Etapa 3: motor de busca — HttpClient central, contrato de conectores + registro, conectores fictícios, migração 0002, SearchEngine (fila persistente, concorrência por fonte, falha isolada, pausa/retomada/interrupção/limpeza, recuperação), API + SSE, tela de Busca com progresso por fonte e lista bruta de vagas.

## 23. Em desenvolvimento
- Nenhuma etapa em andamento. Pendente: teste real do buscador D4 (precisa da chave Brave do autor).

## 24. Próximas tarefas
Teste real do buscador D4 quando houver chave (todas as etapas do plano estão feitas). A linha abaixo é histórica.
Etapa 4 (ver `docs/ROADMAP.md`): normalização, deduplicação (incl. histórico), validação de atividade + cache (HTTP e de validação), compatibilidade e confiabilidade com motivos, ordenação, limite por plataforma e fila secundária. Precisa do currículo do autor para calibrar a compatibilidade.

## 25. Limitações e integrações bloqueadas
- **LinkedIn:** robots.txt proíbe acesso automatizado para qualquer robô; API de vagas fechada a novos parceiros → só modo assistido.
- **Indeed:** permissão de coleta automatizada não confirmada nos Termos → assistido até prova em contrário.
- **GeekHunter:** área do candidato exige login → assistido.
- **Catho / Vagas.com:** robots.txt bloqueia as páginas de busca → assistido.
- **Gupy:** Termos de Uso proíbem agregar/copiar partes da plataforma; sem API pública → assistido.
- **Trampos / Coodesh / Cia de Estágios:** Termos proíbem robôs/meios automatizados ou uso do conteúdo em outras plataformas → assistido.
- Nenhuma fonte é integrada contornando CAPTCHA, login, MFA ou bloqueio.

---

## Regras permanentes de trabalho
1. Não implementar sem entender a finalidade; arquitetura só tão complexa quanto necessário.
2. Não afirmar que uma fonte funciona sem testar com requisição real; registrar data e resultado em `docs/PLATFORMS.md`.
3. Não apagar dados persistentes; toda migração faz backup antes.
4. Não esconder erros: registrar e mostrar mensagem compreensível.
5. Etapa só conta como concluída com testes passando.
6. **Atualizar este arquivo** (ONDE PARAMOS + seções afetadas) e o doc de `docs/` correspondente a cada mudança de arquitetura, stack, pastas, banco, funcionalidades, integrações, regras, fluxos, testes, decisões ou problemas. Registrar no `CHANGELOG.md`.
7. Nunca: guardar senha de plataforma, enviar candidatura, contornar proteção, logar dados do currículo, versionar `.env`/banco/currículo; enviar ao GitHub nada pessoal (conferir antes de cada envio).
8. Sem IA por ora (decisão do autor, 12/12/2026); tudo por regras locais, sem custo.
9. Dados fictícios só em testes e marcados como TESTE; nunca exibir como vaga real.
10. Commits claros ao fim de cada etapa importante. O ramo `main` vai para o GitHub (só com pedido do autor); o ramo local `historico-completo` (histórico antigo, com dados pessoais) **nunca** é enviado.
