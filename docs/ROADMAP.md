# Job Radar — Roadmap

Legenda: ☐ pendente · ◐ em andamento · ☑ concluído e testado.
Regra: uma etapa só fica ☑ com testes passando e `CLAUDE.md` atualizado. Não pular para a próxima etapa estrutural sem validar a anterior.

## Etapa 1 — Planejamento e arquitetura ☑
- ☑ Requisitos analisados; riscos e limites das plataformas levantados (`PLATFORMS.md`)
- ☑ Arquitetura, stack, modelo de dados, conectores, concorrência, cache, pausa/retomada propostos
- ☑ `CLAUDE.md` + docs criados; Git local iniciado
- ☑ D1–D9 aprovadas pelo autor (07/12/2026)

## Etapa 2 — Fundação ☑ (07/12/2026)
Entrega verificável: o app abre uma janela, salva e recarrega o perfil, sem busca ainda.
- ☑ Estrutura `engine/` (pyproject, venv, ruff, pytest) e `ui/` (Vite + React + TS + Vitest)
- ☑ Caminhos em `%LOCALAPPDATA%\JobRadar`, logs com filtro de dados pessoais
- ☑ SQLite: conexão WAL, migrações numeradas com backup automático, schema inicial (configuração)
- ☑ Cifragem DPAPI de perfil e currículos
- ☑ API local (127.0.0.1 + token) e janela pywebview carregando a UI
- ☑ Telas de Perfil, Currículos (várias versões), Preferências, Fontes e Empresas com salvamento claro
- ☑ Testes: 27 Python (configurações, persistência, migração, cifragem, filtro de logs, API) + 9 UI
- ☑ Teste de fumaça do PyInstaller (o .exe abre e a interface carrega)
- ☐ Perfil real do autor (depende do currículo — D8)

## Etapa 3 — Motor de busca ☑ (07/12/2026)
Entrega: buscar com **conectores de teste** (fictícios, marcados TESTE) mostrando progresso real, pausa, retomada e falha isolada.
- ☑ Interface `Connector` + registro
- ☑ Cliente HTTP central: limite por host, robots.txt, retries, detecção de bloqueio (cache HTTP movido para a Etapa 4)
- ☑ Fila persistente de tarefas + orquestrador concorrente
- ☑ Estados e progresso por fonte via SSE; tela principal com botões e contadores
- ☑ Pausar / continuar / interromper / limpar execução (com confirmação)
- ☑ Recuperação após fechamento abrupto
- ☑ Testes: concorrência, falha isolada, pausa, retomada, interrupção, persistência (52 Python no total)

## Etapa 4 — Inteligência de vagas ✅ (2026-12-07)
- ☑ Cache HTTP (ETag/Last-Modified) no `HttpClient`
- ☑ Ignorar vagas `is_test` fora do modo demonstração
- ☑ Normalização (empresa, título, local, modalidade, senioridade, contrato, experiência, salário, datas, seções, tecnologias)
- ☑ Deduplicação (4 níveis + histórico); republicação de descartada feita na Etapa 5
- ☑ Validação de atividade + cache + revalidação manual
- ☑ Classificador de atividade principal + compatibilidade com motivos
- ☑ Confiabilidade com motivos
- ☑ Ordenação, limite por plataforma, fila secundária, descartadas
- ⇢ IA opcional: **movida para depois da Etapa 6** — medir as regras com vagas reais primeiro; tudo já funciona sem IA
- ☑ Conjunto de vagas de teste rotuladas à mão (`engine/tests/data/vagas_rotuladas.json`, 16 casos)

## Etapa 5 — Gestão de candidaturas ✅ (2026-12-07)
- ☑ Ficha da vaga (todos os campos pedidos); status (enviar/enviada/sem interesse/arquivada) com histórico de data e hora
- ☑ Candidatura enviada: data e hora, plataforma, link original preservado, link de acompanhamento, observações (cifrados)
- ☑ Contadores (por status e candidaturas por plataforma), filtros (plataforma, empresa, cargo, data, status, categoria), busca FTS sem acento
- ☑ Exclusão individual e em massa (com confirmação e "não mostrar de novo"); arquivar/descartar em massa; reconsiderar descartada
- ☑ "Não tenho interesse" não volta nas buscas, mesmo republicada com outro ID (chaves + fingerprint + similaridade)
- ☑ Testes de todos os itens acima (unitários, API, migração 3→4, UI)

## Etapa 6 — Integrações reais ← código completo; falta o teste real do buscador (chave do autor)

(uma por vez, cada uma validada e documentada)
1. ☑ Greenhouse / Lever / Ashby (APIs públicas) + descoberta dos quadros das empresas da lista (07/12/2026; testado com requisições reais; calibragem de nota e deduplicação com vagas reais — ver PLATFORMS.md)
2. ☑ Gupy — investigado em 07/12/2026: sem API pública e os Termos proíbem agregar/copiar → modo assistido (item 4)
3. ☑ GitHub — 5 repositórios ativos pela API oficial (07/12/2026; cota sem token tratada com mensagem própria)
4. ☑ Modo assistido: LinkedIn, Gupy, Indeed, GeekHunter, Catho, Vagas.com, InfoJobs, Remotar (links de busca conferidos + importar vaga com busca da versão oficial) — 07/12/2026
5. ☑ Termos lidos em 07/12/2026: Programathor, Nube e CIEE integrados (automático, testados com requisições reais); Trampos, Coodesh e Cia de Estágios em modo assistido (Termos proíbem robôs/uso do conteúdo) — ver PLATFORMS.md
6. ◐ ☑ Himalayas (08/12/2026, API liberada pelos Termos; busca completa pelo app conferida; Remotive descartado) · ☑ Workday investigado (Accenture, PwC, Santander): bloqueia com desafio do Cloudflare → não integrado, vagas via Importar vaga · ◐ Buscador D4 implementado e testado com rede simulada (08/12/2026); teste real aguarda a chave da Brave Search API do autor
7. ✗ IA opcional **removida em 12/12/2026** a pedido do autor (custo zero; a nota sempre foi por regras). Era (08/12/2026): "Analisar com IA" na ficha completa nível/contrato/anos/tecnologias que as regras não acharam; cache em `ai_cache`; testes com API simulada. Teste real aguarda `ANTHROPIC_API_KEY` do autor

## Melhorias pedidas pelo autor (12/12/2026, v0.2.0)
- ☑ Importar currículo de arquivo (PDF/docx/odt/txt) com revisão manual
- ☑ Explicações nas telas Perfil, Preferências e Empresas
- ☑ Sininho de avisos para empresas seguidas + busca automática a cada N horas (com o app aberto)
- ☐ Não verificado com arquivo real do autor: importação de PDF gerado pelo Word/Canva (testado com PDF montado no teste e .txt pela tela)

## v0.3.0 (12/12/2026)
- ☑ Modo captura (telinha, Salvar/Ignorar, nada salvo sem clique)
- ☑ Perfil novo em branco com guia de preenchimento; preferências mantêm os padrões
- ☑ GitHub público (github.com/DiogoReisDev/job-radar): README, licença MIT, histórico novo, e-mail privado nos commits, docs sem dados pessoais
- ☐ Não verificado com páginas reais: extração de cargo/empresa/local do Ctrl+A do LinkedIn/Gupy/Indeed (testada com textos fictícios no formato delas; quando errar, corrige-se na telinha)

## Etapa 7 — Testes e distribuição (concluída em 08/12/2026, aprovada pelo autor)
- ☑ Suíte completa + correções + otimização (223 Python + 28 UI; .exe 47 MB, abre em ~8–10 s; teste de fumaça agora confere o SDK da IA no .exe)
- ☑ Instalador (Inno Setup 6.7.3), ícone (`packaging/make_icon.py`), versão 0.1.0 no .exe e no instalador
- ☑ Validação o mais limpa possível: Windows Home não tem Sandbox → instalação real no usuário, app aberto com PATH sem Python/Node e pasta de dados de TESTE, atualização por cima e desinstalação (dados mantidos, banco real intocado)
- ☑ Guia de instalação (`docs/INSTALL.md`)
- ☐ Não verificado: aviso de WebView2 ausente (o PC de teste tem o WebView2) e telas do instalador no modo interativo (teste foi silencioso)
