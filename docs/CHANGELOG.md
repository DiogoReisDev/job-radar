# Changelog

## 2026-12-17 — v0.4.0: vários currículos, com indicação de qual enviar
- **Arquivo de cada currículo** (tela Currículos → "Arquivo para enviar"): anexar PDF/Word, trocar, renomear, "Mostrar na pasta" (Explorador com o arquivo selecionado) e "Copiar caminho". Os arquivos ficam em `%LOCALAPPDATA%\JobRadar\curriculos`, com o nome de envio e **sem cifra** (precisam ser anexados nos sites); os dados do currículo continuam cifrados no banco. Só PDF/Word de verdade (confere a assinatura), até 5 MB, nome sempre dentro da pasta. Importar de arquivo já guarda o PDF/Word. Excluir o currículo apaga o arquivo.
- **Indicação de qual enviar:** na lista ("📄 Enviar: …"), na ficha e na janelinha de captura, com o motivo. Regras locais em `intel/resume_pick.py` (ver SCORING): foco do currículo × área da vaga, tecnologias que ele mostra em uso e idioma do anúncio. Só entram currículos com arquivo. Não muda a nota.
- Campos novos no currículo: **Foco** (vazio = deduzido pelo nome/texto) e **Idioma do arquivo**. Migração 0009 (`file_name`, `file_added_at`).
- **Importação corrigida:** "Empresa — Cargo" não troca mais os dois; projetos são separados mesmo sem linha vazia no PDF; cursos não são mais cortados na vírgula; nome repetido no topo da página, "Key Projects", "Native Portuguese" e "expected graduation" reconhecidos.
- "Estágio em Dados", "Análise de Dados" e parecidos agora são reconhecidos como área de Dados (`fit.RULES_VERSION` 6: notas recalculadas na próxima leitura).
- Janelinha de captura um pouco mais alta (720 px). 286 testes Python + 41 UI; telas conferidas no navegador interno com currículos e vagas de TESTE.

## 2026-12-12 — v0.3.1: Outras plataformas mais enxuta, buscas abertas, ignoradas lembradas
- **Links de busca:** um link por cargo. O local é escolhido uma vez (botões Barueri / Osasco / São Paulo / Remoto, conforme o Perfil) em vez de 4 links por linha; os 8 primeiros cargos aparecem e o resto fica em "Mostrar todos". LinkedIn (`distance=25`, ~40 km) e Indeed (`radius=50`) já incluem as cidades vizinhas na busca por cidade (Indeed conferido no navegador; LinkedIn só no formato, pede login). Texto da tela explica que cada link abre uma lista de vagas e como usar com o modo captura.
- **"✓ aberta hoje às HH:MM"** ao lado de cada busca aberta, com contador "N de M buscas abertas"; a marca some depois de 7 dias (tabela `assisted_opened`, `POST /api/assisted/opened`, migração 0008).
- **Ignorar que lembra:** a vaga ignorada na janelinha fica guardada (`capture_ignored`); copiada de novo, aparece "Você já ignorou esta vaga em DD/MM".
- **Captura na página de busca:** o Ctrl+A na tela de busca (lista à esquerda + vaga aberta à direita) agora pega a vaga aberta: o cargo é o mais próximo antes de "Sobre a vaga"/"Descrição da vaga", e a lista fica fora da descrição. Linhas "Competências: …" não viram cargo.
- 261 testes Python + 35 UI; tela conferida no navegador interno com dados de TESTE.

## 2026-12-12 — README completo
- README reescrito para quem procura emprego: por que o app existe, funções, diferenciais, modo captura passo a passo, como a nota funciona, fontes, baixar/instalar, configurar, uso no dia a dia, privacidade, perguntas frequentes e seção para desenvolvedores. Imagens das telas em `docs/img/` (modo demonstração, dados fictícios [TESTE]).

## 2026-12-12 — v0.3.0: modo captura, perfil em branco com guia, preparação para o GitHub
- **Modo captura** (barra lateral → "⧉ Modo captura" ou Outras plataformas): janela pequena, sempre por cima. O usuário copia a vaga que está vendo (Ctrl+A, Ctrl+C) e a telinha mostra na hora a nota, os motivos, tecnologias que tem/faltam, se a vaga já está no app ou foi descartada; Ctrl+L, Ctrl+C na barra de endereço traz o link. **Nada é salvo sem clicar em Salvar** (vai para Candidaturas → Novas, com busca da versão oficial); **Ignorar** descarta sem rastro. Cargo, empresa e local editáveis com "Recalcular a nota". Só lê a área de transferência com a telinha aberta (fechar desliga), só aproveita texto com cara de anúncio, nunca loga o conteúdo; quem copia é o usuário (o app não acessa a plataforma). Campo "cole aqui" de reserva. Código: `capture/` (clipboard via ctypes, parse, service), `api/capture.py`, `CaptureWindow.tsx`.
- **Perfil novo em branco** (para outras pessoas usarem): sem cidades, áreas, contratos, senioridades nem cargos pré-preenchidos. Seção vazia = **sem preferência ainda** (não bloqueia nem tira pontos; a nota avisa o que preencher), nunca "recusa tudo". Guia "Comece por aqui" no Perfil e "Antes da primeira busca" na Busca (5 passos), selo "Necessário para a busca" nas seções, explicação nos campos e botão "Adicionar todas as sugestões" de cargos. O perfil já salvo de quem usa não muda. `fit.RULES_VERSION` 5.
- **GitHub público** (github.com/DiogoReisDev/job-radar): `README.md`, `LICENSE` (MIT), documentos sem dados pessoais, comentário pessoal tirado da migração 0006. O GitHub recebeu um histórico novo; o histórico antigo ficou só no PC. Conferido: nenhum currículo, banco ou `.env` enviado.
- 258 testes Python + 33 UI. Conferido no navegador interno com dados de TESTE (guia com perfil vazio, sugestões, telinha com nota, link e Salvar); segunda janela do pywebview testada à parte.

## 2026-12-12 — v0.2.1: opção "Graduação" na formação
- O autor notou que não havia "Graduação" no grau da formação. Novo grau `graduacao` ("Graduação (faculdade)"), que passa a ser o padrão de uma formação nova; Bacharelado, Tecnólogo e Licenciatura aparecem como "Graduação — …"; Técnico virou "Técnico (nível médio)" e Pós "Pós-graduação / MBA"; explicação embaixo do campo.
- Importar currículo: "Graduação em …" vira `graduacao` (antes presumia bacharelado).
- A nota não usa o tipo de grau (só a situação: cursando/concluído…), então nenhuma nota muda. 249 testes Python + 29 UI; conferido no navegador interno (lista, ajuda e salvamento com dados de TESTE).

## 2026-12-12 — v0.2.0: importar currículo, explicações nas telas, sininho de avisos
- **Importar currículo de arquivo** (tela Currículos → "Importar de arquivo"): PDF, Word (.docx), OpenDocument (.odt), .txt/.md, até 5 MB. Lido no próprio computador (`settings/resume_import.py`; PDF com `pypdf`, docx/odt pelo XML interno), vira uma **versão nova** para conferir e editar; a principal só muda com "Tornar principal". Só preenche o que está escrito: tecnologia sem nível escrito fica "Básico"; avisos dizem o que conferir. `.doc` antigo e PDF escaneado/protegido dão mensagem clara. Log registra só extensão e contagens (nunca o conteúdo). Rota `POST /api/resumes/import`.
- **Perfil:** aviso no topo dizendo quais seções decidem a busca e a nota; "Dados pessoais" marcados como só registro (não entram na busca nem na nota).
- **Preferências:** introdução, descrição de cada seção e explicação embaixo de cada campo (o que faz e o efeito de aumentar/diminuir).
- **Empresas:** texto "como funciona" (quadro, Descobrir, aviso no sininho), coluna "Ativa" virou **Seguir**, dicas nos botões; a mensagem de quadro não encontrado não promete mais integração com Gupy/Workday.
- **Sininho de avisos 🔔** (barra lateral) + tela **Avisos**: ao fim de toda busca (concluída ou interrompida), vagas novas compatíveis (nota ≥ mínima, não bloqueadas, não encerradas, não tratadas) de empresas **seguidas** viram um aviso por empresa ("Empresa: N vagas compatíveis com o seu perfil (áreas)… Abra a Busca para conferir e enviar seu currículo"). Casamento pelo nome normalizado, de qualquer fonte. Cada vaga avisa uma vez (`notified_opportunities`). Marcar lido, marcar todos, apagar lidos.
- **Busca automática** (Preferências → "Buscar sozinho a cada N horas", padrão 12, 0 = desligada): com o app aberto, refaz a busca quando a última começou há mais de N horas. Só depois da 1ª busca manual e nunca por cima de busca em andamento/pausada. Com o app fechado nada roda.
- Migração 0007: tabelas `notifications` e `notified_opportunities`.
- 248 testes Python + 29 UI. Conferido no navegador interno com dados de TESTE: importação de currículo .txt, busca de demonstração gerando aviso de empresa seguida, sininho com contador, "Ver na Busca" marcando como lido.

## 2026-12-12 — v0.1.1: IA removida (custo zero)
- A pedido do autor: sem custo por análise e app mais enxuto no início. A nota de compatibilidade sempre foi 100% por regras locais; a IA só existia como botão sob pedido na ficha e nunca rodou na busca, então a lista principal não muda.
- Removidos: pacote `ai/`, rota `POST /api/opportunities/{id}/ai`, painel "Análise com IA" da ficha, seção "Inteligência artificial" e opção `use_ai` das Preferências, `ai_configured` do `/api/status`, dependência `anthropic`, `ANTHROPIC_API_KEY`/`JOBRADAR_AI_MODEL` do `.env.example`, conferência do SDK no teste de fumaça.
- Migração 0006: apaga a tabela `ai_cache` (era só cache; backup antes, como toda migração). Preferências antigas com `use_ai` continuam carregando (chave desconhecida é ignorada).
- Código antigo no histórico do Git (19a8a35). 218 testes Python + 25 UI.

## 2026-12-08 — Etapa 7 (testes e distribuição)
- Instalador Inno Setup (`packaging/JobRadar.iss`): só para o usuário (sem administrador) em `%LOCALAPPDATA%\Programs\Job Radar`, em português, atalho no menu Iniciar (área de trabalho opcional), confere o WebView2 Runtime e oferece a página oficial se faltar. A desinstalação **não apaga** `%LOCALAPPDATA%\JobRadar` e avisa onde os dados ficaram.
- `build.ps1 -Installer` gera `dist\JobRadar-Setup-X.Y.Z.exe` (23 MB); versão lida de `__init__.py` e gravada nas propriedades do .exe; ícone de radar gerado por `packaging/make_icon.py` (só biblioteca padrão).
- Teste de fumaça também confere que o SDK `anthropic` (importado só sob pedido) foi empacotado.
- Teste de instalação no usuário: instalar → abrir com PATH sem Python/Node e pasta de TESTE → atualizar por cima → desinstalar: tudo OK; banco real não foi tocado.
- `docs/INSTALL.md`: requisitos, instalar/atualizar/desinstalar, onde ficam os dados, `.env`, problemas comuns.
- Não verificado: aviso de WebView2 ausente e telas do instalador no modo interativo.

## 2026-12-08 — Etapa 6, item 7 (IA opcional)
- `ai/provider.py`: extração de requisitos de UMA vaga pelo SDK oficial `anthropic` (saída estruturada Pydantic), modelo `claude-opus-5-5` (ou `JOBRADAR_AI_MODEL`). Só o título e o texto da vaga são enviados.
- Ficha da vaga: painel "Análise com IA (opcional)" com o botão **Analisar com IA** (`POST /api/opportunities/{id}/ai`). O resultado só completa nível/contrato/anos/tecnologias que as regras não acharam e a nota é refeita.
- Migração 0005: tabela `ai_cache` (resultado por hash do texto; vale nos recálculos).
- Dependência nova: `anthropic>=2.18` (importada só quando a análise é pedida).
- **Não testado com requisição real** (sem chave). Testes com a API simulada: `test_ai.py` (5) + 3 da UI; 223 testes Python + 28 UI.

## 2026-12-08 — Etapa 6, item 6 (parte 3: buscador D4)
- `connectors/search_discovery.py`: descobre quadros Greenhouse/Lever/Ashby de empresas fora da tela Empresas pela Brave Search API (chave do usuário no `.env`); as vagas vêm da API oficial do ATS. 3 consultas por busca, sem dado pessoal.
- Registro: a fonte só entra com `SEARCH_API_KEY` preenchida. Seed: fonte `buscador`.
- **Não testado com requisição real** (sem chave ainda). Testes com rede simulada: `test_search_discovery.py` (6); 218 testes Python + 25 UI.

## 2026-12-08 — Etapa 6, item 6 (parte 2: Workday investigado, busca com Himalayas)
- Workday: sites achados para Accenture, PwC e Santander; Termos lidos (nenhum proíbe robôs), mas o endpoint JSON responde HTTP 429 com desafio do Cloudflare ao cliente do app → **não integrado** (seria contornar proteção). Vagas dessas empresas via Importar vaga.
- `net/http.py`: 429 com desafio anti-robô (`cf-mitigated`, página de desafio) agora é bloqueio — fonte pausada sem novas tentativas. Teste novo em `test_http.py`.
- Busca completa pelo app só com o Himalayas: 38 únicas → 10 na lista principal, 28 na secundária (motivos conferidos).
- 212 testes Python + 25 UI.

## 2026-12-08 — Etapa 6, item 6 (parte 1: Himalayas)
- `connectors/himalayas.py`: vagas remotas de entrada abertas ao Brasil pela API pública do Himalayas (Termos liberam a API, não o site). 1 consulta por termo do perfil, só a 1ª página (o robots.txt bloqueia a paginação). Validação pela própria API (empresa + título, `expiryDate`).
- Teste real: 23 requisições, 38 vagas únicas, validação ativa/expirada conferida.
- Seed: fonte `himalayas` implementada; "Importar vaga" reconhece links do Himalayas.
- Remotive descartado (API grátis com 14 vagas). Workday e buscador (D4) seguem pendentes — ver PLATFORMS.md.
- Testes: `test_himalayas.py` (6); 211 testes Python + 25 UI.

## 2026-12-07 — Etapa 6, item 5 (Programathor, Nube, CIEE; Trampos, Coodesh e Cia de Estágios assistidos)
- Termos de Uso das 6 plataformas lidos: Programathor, Nube e CIEE não proíbem acesso automatizado → conectores automáticos; Trampos (proíbe robô/crawler), Coodesh (proíbe bots sem autorização) e Cia de Estágios (restringe uso do conteúdo em outras plataformas) → modo assistido.
- `connectors/programathor.py`: lista pública + JobPosting da página da vaga (só para não Sênior); validação pela análise padrão (validThrough + botão).
- `connectors/nube.py`: lista e detalhe JSON do painel público; só estágios de tecnologia; modalidade do detalhe; validação pelo detalhe (validThrough).
- `connectors/ciee.py`: vitrine pública por área (Informática superior e técnico), paginada; validação pela própria vitrine (`codigoVaga`).
- `assisted/links.py`: links de Trampos (termo + cidade), Coodesh (só termo, "Todos os locais") e Cia de Estágios (página de vagas). `importer.py`: reconhece links de Nube, CIEE e Cia de Estágios.
- Seed: Programathor, Nube e CIEE marcados como implementados; Trampos, Coodesh e Cia de Estágios passam a `assisted` com a nota dos Termos.
- Classificador calibrado com as vagas reais das vitrines (`fit.RULES_VERSION = 4`; ver SCORING.md); 3 vagas rotuladas novas (26 no total).
- UI: texto da tela Outras plataformas lista as plataformas a partir das fontes (antes era fixo).
- Testes: `test_br_boards.py` (14); 205 testes Python + 25 UI.

## 2026-12-07 — Etapa 6, itens 2–4 (Gupy, GitHub, modo assistido)
- **Gupy:** investigada — sem API pública (o portal usa API interna) e os Termos de Uso proíbem agregar/copiar partes da plataforma → modo assistido (seed atualizado).
- `connectors/github.py`: issues abertas (últimos 60 dias) de backend-br, frontendbr, soujava, react-brasil e dotnetdevbr pela API oficial; título "[Local] Cargo na Empresa", rótulos como local/nível/contrato, filtro Brasil, validação pelo estado da issue, `GITHUB_TOKEN` opcional só no cabeçalho.
- `net/`: erro `RateLimited` (cota da API acabou, com horário de liberação) separado de "bloqueada"; motor encerra só aquela fonte com a mensagem; `api.github.com` em `OFFICIAL_PUBLIC_API_HOSTS`.
- `assisted/links.py`: links de busca para LinkedIn, Gupy, Indeed, Vagas.com, Catho, InfoJobs, Remotar e GeekHunter (formatos conferidos no navegador).
- `assisted/importer.py` + `POST /api/assisted/import`: importar vaga colada; procura a versão oficial no quadro Greenhouse/Lever/Ashby da empresa; nunca acessa plataforma assistida. `GET /api/assisted/links`.
- Motor: "Revalidar" não acessa plataforma em modo assistido; `fetch_board` (quadro oficial fora de uma busca). IntelService: `ingest_one` (vaga fora de uma execução) e `mark_not_checked`. `intel_repo.upsert_posting`/`prelink_posting`.
- Seed: fonte "manual" (site de empresa colado); plataformas assistidas marcadas como atendidas (links + importação); GeekHunter com o endereço novo.
- Normalização: "Nova Lima, Brasil" reconhece a cidade.
- UI: tela **Outras plataformas** (importar vaga com ficha do resultado + links por plataforma); tela Fontes mostra "Links e importação" nas assistidas.
- Testes: `test_github.py` (9), `test_assisted.py` (25), `assisted.test.tsx`.

## 2026-12-07 — Etapa 6, item 1 (Greenhouse, Lever e Ashby)
- `connectors/ats.py`: conectores reais das APIs públicas de vagas do Greenhouse (1 requisição por quadro), Lever (páginas de 100) e Ashby (com remuneração). Filtro de local na coleta (só Brasil ou remota sem outro país), modalidade e tipo de contratação na descrição, estágio reconhecido. Estar na listagem oficial confirma a vaga como ativa; "Revalidar" consulta a API (404/sumiu = expirada).
- `connectors/discovery.py`: "Descobrir" o quadro de uma empresa nos três ATS (até 4 identificadores derivados do nome; grava sozinho só com o nome inteiro, senão sugere para conferir) e "Verificar" um quadro gravado. `clean_board` aceita o link colado.
- `connectors/registry.py`: conectores reais montados a partir das empresas ativas com ATS e quadro preenchidos. Motor usa os conectores reais por padrão e explica quando nenhuma fonte tem o que buscar.
- `net/http.py`: `OFFICIAL_PUBLIC_API_HOSTS` (só `api.ashbyhq.com`): robots.txt que responde 401/403 não bloqueia uma API pública documentada pela própria plataforma.
- Seed: Greenhouse/Lever/Ashby marcadas como implementadas; `sources.implemented` gravado; `company_set_board`. Sugestões de quadros conferidos (`GET /api/companies/suggestions`).
- API: `POST /api/companies/{id}/discover`, `POST /api/companies/{id}/verify`.
- UI (tela Empresas): Descobrir por empresa e "Descobrir quadros das N não identificadas", Verificar, candidato com "conferir"/"usar", link "abrir quadro", sugestões com "Adicionar".
- Calibragem com vagas reais: classificador exige termo técnico no título ou evidência no trabalho; títulos de outras áreas viram "Outra área"; mais termos de senioridade (leader, supervisor, diretor, master…); Sênior/Liderança bloqueia sempre; nível não informado = 70%; `fit.RULES_VERSION` recalcula notas e senioridade gravadas.
- Deduplicação corrigida com vagas reais: mesmas palavras no título, local comparado também fora da lista de cidades (inclusive no fingerprint), parênteses só de ruído removidos do título, "Cidade, Estado, País" reconhece a cidade.
- Testes: `test_ats.py` (31, rede simulada), casos de deduplicação reais reescritos como TESTE, 7 vagas rotuladas novas (23 no total), `companies.test.tsx`.

## 2026-12-07 — Etapa 5 (gestão de candidaturas)
- Migração `0004_candidaturas`: `tracking`, `status_history`, `rejection_fingerprints` + `rejection_keys`, `opportunities_fts`.
- `db/tracking_repo.py` e `tracking/` (TrackingService): status com histórico, candidatura (data e hora local → UTC, plataforma, link original, link de acompanhamento e observações cifrados com DPAPI), contadores, candidaturas por plataforma, histórico com filtros + busca FTS, exclusão individual/em massa com "não mostrar de novo", arquivar/descartar em massa, reconsiderar, liberar bloqueios de vagas excluídas.
- Intel: vaga nova que é republicação de descartada entra direto como "sem interesse" (com nota e data do descarte) e não é validada; vagas tratadas (enviada/sem interesse/arquivada) saem das listas da busca para a aba "Já tratadas" e não contam como aprovadas; ficha traz seções de requisitos/diferenciais.
- API: `PUT /api/opportunities/{id}/tracking`, `DELETE /api/opportunities/{id}?block_future=`, `POST /api/opportunities/bulk`, `GET /api/tracking/summary|options|opportunities`, `DELETE /api/tracking/orphan-blocks`. Rotas de oportunidade saíram de `api/search.py` para `api/tracking.py`.
- UI: tela **Candidaturas** (contadores clicáveis, por plataforma, filtros, tabela com seleção, ações em massa com confirmação, paginação, ficha); ficha reutilizável (`components/OpportunitySheet.tsx`) também na Busca; aba "Já tratadas" e selos de status; aviso quando a vaga aberta muda de aba.

## 2026-12-07 — Etapa 4 (inteligência de vagas)
- Migração `0003_inteligencia`: `opportunities`, vínculo em `postings`, `run_opportunities`, `validations`, `http_cache`; `tasks` aceita `validate`.
- `intel/`: normalização, deduplicação (id → ATS → URL → fingerprint → similaridade), classificador de atividade, compatibilidade (8 componentes + bloqueios + tetos + palavras-chave), confiabilidade, validação em 5 estados com cache, ranking com limite por plataforma e fila secundária.
- Motor: análise logo após cada página; tarefas `validate` na fila da fonte; recuperação de vagas não analisadas ao continuar; validações que não rodaram viram "não verificada".
- `HttpClient`: cache HTTP com ETag/Last-Modified.
- API: `GET /api/search/runs/{id}/opportunities`, `GET /api/opportunities/{id}`, `POST /api/opportunities/{id}/revalidate`.
- Tela Busca: abas Principais / Fila secundária / Descartadas, agrupadas por plataforma, com as duas notas, estado, "também em", motivos e painel "Por que essa nota?" com "Revalidar agora".
- Demonstração: vagas fictícias variadas (áreas, locais, contratos) e estado de atividade simulado.
- Dependência nova: `rapidfuzz`. IA opcional adiada para depois da Etapa 6.

## 2026-12-07 — Perfil real (D8)
- Formação: novos estados `a_iniciar` (início previsto) e `nao_concluido` (modelo, tipos da UI e rótulos).
- Perfil e currículo principal do autor importados direto no banco local cifrado (fora do repositório; script temporário apagado).
- `intel/keywords.py`: sinônimos (JS = JavaScript, Node = Node.js…), comparação sem acento e busca em texto com fronteira de palavra (Java ≠ JavaScript).
- `connectors/queries.py`: termos de busca = cargos + palavras-chave extras combinadas com as senioridades; conector de demonstração passa a usar.
- `POST /api/profile/search-terms`: prévia dos termos sem gravar. Tela Perfil: "Palavras-chave extras", tecnologias do currículo principal e prévia dos termos.
- Decisões: contratos estágio/CLT/trainee; estágio sem penalidade se o curso ainda não começou.

## 2026-12-07 — Etapa 3 (motor de busca)
- `net/http.py`: cliente HTTP central (limite por site + Crawl-delay, robots.txt com cache, 3 tentativas para timeout/5xx/429, bloqueio em 401/403/CAPTCHA sem contorno).
- `connectors/`: contrato `Connector`, registro, conectores FICTÍCIOS de demonstração (`JOBRADAR_DEMO=1`).
- Migração `0002_execucao`: `runs`, `run_sources`, `tasks`, `postings` (permanente), `run_postings`.
- `pipeline/engine.py`: SearchEngine com fila persistente, concorrência por fonte, falha isolada, pausar/continuar/interromper/limpar, recuperação após queda.
- API `/api/search/*` + progresso ao vivo por SSE; tela de Busca com contadores, progresso por fonte (porcentagem só quando mensurável) e lista bruta de vagas.
- Corrigido durante os testes: chave da tarefa não incluía a fonte (fontes com o mesmo termo se anulavam); mensagem final de erro da fonte era sobrescrita por falha concorrente.
- Testes: 52 Python + 9 UI.

## 2026-12-07 — Etapa 2 (fundação)
- Decisões D1–D9 aprovadas.
- Núcleo Python (`engine/`): pastas de dados, `.env`, logs com filtro de dados pessoais, cifragem DPAPI, SQLite com migrações numeradas (backup antes, transação, recusa banco mais novo), `ConfigService`, API FastAPI com token, janela pywebview, CLI (`serve`, `info`, `--smoke-test`).
- Migração `0001_configuracao`: `settings`, `profile`, `resume_versions`, `sources`, `company_boards`.
- Interface (`ui/`): telas Busca (placeholder com checklist), Perfil, Currículos, Preferências, Fontes, Empresas.
- Empacotamento: `packaging/build.ps1` (PyInstaller onedir, ~34 MB) com teste de fumaça.
- Testes: 27 Python + 9 UI, todos passando.

## 2026-12-07 — Etapa 1 (planejamento)
- Projeto criado em `%USERPROFILE%\Desktop\job-radar`, Git local iniciado.
- Pesquisa de fontes: robots.txt das 14 plataformas, APIs públicas de ATS (Greenhouse, Lever, Ashby), situação do LinkedIn e Indeed, repositórios de vagas no GitHub.
- Documentos: `CLAUDE.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, `docs/PLATFORMS.md`, `docs/SCORING.md`, `docs/ROADMAP.md`.
- Nenhum código de aplicação ainda. Aguardando aprovação das decisões D1–D9.
