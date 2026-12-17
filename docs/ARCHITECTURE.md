# Job Radar — Arquitetura

> Status: **proposta da Etapa 1, aguardando aprovação** (ver decisões D1–D9 no `CLAUDE.md`).
> Nada aqui está implementado ainda.

## 1. Visão geral

```
┌──────────────────────────── Processo único (JobRadar.exe) ───────────────────────────┐
│                                                                                     │
│  Janela (pywebview → WebView2 do Windows)                                           │
│  └─ UI React + TypeScript (arquivos estáticos já compilados)                        │
│        │  HTTP + SSE em 127.0.0.1:<porta aleatória>, com token de sessão            │
│        ▼                                                                            │
│  API local (FastAPI/uvicorn)  ── só traduz pedidos; nenhuma regra de negócio aqui   │
│        │                                                                            │
│        ▼                                                                            │
│  Núcleo (pacote Python `job_radar`, sem nenhuma dependência da UI)                  │
│   ├─ pipeline/   orquestrador, fila persistente de tarefas, pausa/retomada          │
│   ├─ net/        cliente HTTP único: limite por host, robots.txt, cache, retries    │
│   ├─ connectors/ um módulo por fonte, todos com a mesma interface                   │
│   ├─ intel/      normalização, deduplicação, atividade, confiabilidade, compatib.   │
│   ├─ tracking/   status, candidaturas, contadores, filtros, exclusões               │
│   └─ db/         SQLite (WAL) + migrações numeradas + repositórios                  │
│                                                                                     │
└─────────────────────────────────────────────────────────────────────────────────────┘
Dados do usuário: %LOCALAPPDATA%\JobRadar\  (banco, cache, logs) — fora do repositório.
```

Princípios:
- **Núcleo independente da interface.** O núcleo roda sozinho (CLI `python -m job_radar ...`) e é todo testável sem janela.
- **Um único cliente HTTP** para todos os conectores: é ali que ficam limite de requisições, respeito ao robots.txt, cache e identificação honesta (User-Agent `JobRadar/x.y (uso pessoal)`). Conector nenhum faz requisição por fora dele.
- **Só regras locais.** Toda decisão (área, nível, contrato, tecnologias, nota) é tomada por regras no próprio computador, sem custo e sem enviar dados. A IA opcional foi feita e depois removida (ver §9).
- **Falhas isoladas.** Cada fonte roda na sua própria tarefa; exceção numa fonte vira estado `erro` daquela fonte, nunca derruba o resto.

## 2. Stack recomendada (D1)

| Camada | Escolha | Por quê |
|---|---|---|
| Núcleo | **Python 3.13** + asyncio | Melhor ecossistema para HTTP/HTML/texto (httpx, selectolax, rapidfuzz). Python 3.13 já instalado. |
| HTTP | **httpx** (async) | Assíncrono, timeouts finos, fácil de simular em teste (respx). |
| HTML | **selectolax** | Parser rápido (C), bem mais leve que BeautifulSoup. |
| Similaridade | **rapidfuzz** | Fuzzy matching rápido em C, para deduplicação. |
| Modelos | **pydantic v2** | Validação de dados de conectores e configurações. |
| API local | **FastAPI + uvicorn** | Contrato claro UI↔núcleo, SSE para progresso, permite desenvolver a UI no navegador com hot reload. |
| Banco | **SQLite** (WAL, FTS5) | Local, zero instalação, rápido; FTS5 para busca no histórico. |
| Janela | **pywebview** (WebView2) | Usa o motor web que já vem no Windows 10/11; sem Chromium embutido (Electron) e sem Rust (Tauri). |
| Interface | **React + TypeScript + Vite** | Stack que o autor já usa; CSS simples, sem biblioteca de animação. |
| Empacotamento | **PyInstaller** (onedir) + **Inno Setup** | Gera pasta com .exe e um instalador por usuário (sem administrador). Ver `docs/INSTALL.md`. |
| Testes | **pytest**, pytest-asyncio, respx; **Vitest** na UI | |

Alternativas avaliadas:
- **Tauri + Python como sidecar**: janela leve, mas exige Rust (não instalado) e dois empacotamentos (Rust + PyInstaller) — mais pontos de falha para pouco ganho.
- **Electron**: ~150 MB+ e mais memória; contraria a prioridade de leveza.
- **PySide6 (Qt) puro em Python**: um só idioma e muito estável, mas a UI fica mais trabalhosa de evoluir e foge da stack conhecida. É o plano B se o WebView2 der problema.

## 3. Fluxo de uma busca

```
Iniciar busca
  → cria `run` + uma `run_source` por fonte ativa
  → para cada fonte, enfileira tarefas `collect` (uma por consulta: termo × local)
Workers (asyncio, concorrentes por fonte; limite por host no cliente HTTP)
  collect   → busca listagem, grava `postings` (observação bruta da fonte)
            → enfileira `detail` quando a listagem não traz descrição completa
  detail    → completa a descrição
  normalize → empresa/título/local/modalidade/senioridade/datas canônicos
  dedupe    → liga a `opportunity` existente ou cria nova (inclui histórico permanente)
  validate  → checa atividade (respeitando cache) → `validations`
  score     → compatibilidade + confiabilidade → `scores` (com motivos)
Ao fim (ou a cada lote): ranking por fonte → até N (=10) por plataforma na lista principal;
                         abaixo do limite mínimo → fila secundária.
```

Cada etapa é uma **tarefa persistida** na tabela `tasks` (ver DATABASE.md). As etapas são idempotentes: rodar de novo a mesma tarefa não duplica nada.

**Como ficou implementado (Etapa 4):**
- Tarefas na fila: só `collect` e `validate`. `detail` fica para quando um conector real precisar (Etapa 6).
- Normalizar, deduplicar e pontuar rodam **logo depois de cada página coletada**, no mesmo worker (`IntelService.ingest`), sem `await` no meio — não há como pausar no meio disso. Se o app cair entre a coleta e a análise, `ingest_pending` reprocessa ao continuar.
- `validate` entra na fila **da mesma fonte**, só para vagas que podem ir à lista principal (sem bloqueio e com nota ≥ mínimo). Fonte com listagem oficial (`listing_confirms_active`) confirma sem requisição extra. Cache por URL com TTL por estado.
- Ao terminar a busca, vagas cuja validação não rodou (fonte encerrada por erro/bloqueio) viram `nao_verificada`, com motivo.
- Ranking (≤ N por plataforma, fila secundária, descartadas) é **calculado na consulta**, a partir das notas gravadas: mudar limite/mínimo/pesos vale na hora. Se perfil, currículo principal ou preferências mudarem, as notas são recalculadas na próxima consulta (assinatura do contexto guardada em `fit_details.ctx`).

## 4. Concorrência e controle de execução

- Um `asyncio` event loop numa thread do núcleo; a API e a janela não bloqueiam nele.
- **Por fonte:** uma tarefa-coordenadora que consome a fila daquela fonte, com até `max_concurrency` (padrão 2) tarefas simultâneas.
- **Por host:** token bucket no cliente HTTP (padrão 1 req/s; respeita `Crawl-delay` do robots.txt quando maior) + semáforo de conexões. Duas fontes que batem no mesmo host compartilham o limite.
- **Global:** semáforo de conexões totais (padrão 8).
- **Validação e pontuação** usam outra fila, para a coleta não esperar a validação.
- **Retries:** só para erros transitórios (timeout, 429, 5xx), com espera exponencial e teto; 429 respeita `Retry-After`. 403/401 e CAPTCHA **não** têm retry: a fonte vai para `bloqueada` e isso aparece na tela.

## 5. Pausa, retomada e interrupção

- **Pausar:** liga uma flag; os coordenadores param de pegar tarefas novas. Tarefas em andamento recebem até X s para terminar; as que não terminam são canceladas e voltam para `pending` (por isso precisam ser idempotentes). Estado da run = `paused`, gravado no banco.
- **Continuar:** relê do banco as tarefas `pending` (e `running` órfãs, de um fechamento abrupto) e continua. Nada concluído é refeito.
- **Fechar o app no meio:** ao abrir, runs `running` viram `paused` automaticamente; o usuário escolhe continuar.
- **Interromper:** cancela tudo, run = `stopped`. Resultados ficam visíveis.
- **Limpar execução:** pede confirmação e apaga só dados da run (tarefas, vínculo run↔vaga, estados por fonte). **Nunca** apaga `opportunities` com status do usuário, candidaturas ou histórico.

## 6. Progresso honesto

Cada `run_source` publica: estado (`aguardando`, `coletando`, `detalhando`, `validando`, `pontuando`, `concluída`, `pausada`, `erro`, `bloqueada`, `assistida`), contadores (coletadas, validadas, aprovadas, descartadas, erros) e **porcentagem só quando mensurável** (`tarefas concluídas / tarefas conhecidas`, e só depois de a fonte informar o total de páginas). Sem total conhecido, a UI mostra a etapa e os contadores, sem barra fictícia. A UI recebe isso por **SSE** (eventos agregados a cada ~300 ms, para não sobrecarregar).

## 7. Interface de um conector

```python
class Connector(Protocol):
    id: str                      # "greenhouse", "gupy", ...
    name: str
    tier: Literal[1, 2, 3, 4]    # prioridade de fonte
    mode: Literal["auto", "assisted", "manual"]
    source_kind: Literal["ats", "company", "board", "aggregator", "community"]

    def build_queries(self, profile, settings) -> list[Query]: ...
    async def collect(self, query, http) -> CollectResult:      # postings + total/pages se souber
    async def fetch_detail(self, posting, http) -> Posting:     # opcional
    async def check_liveness(self, posting, http) -> Evidence:  # opcional; usa o genérico se faltar
    def assisted_links(self, profile) -> list[AssistedLink]:    # para modo "assisted"
```

- Registro automático (`connectors/registry.py`): adicionar fonte = criar um arquivo + linha de configuração. O núcleo não muda.
- Fontes de ATS (Greenhouse, Lever, Ashby, Gupy por empresa…) são **um conector por ATS**, alimentado pela lista editável de empresas (`company_boards`).
- `mode = "assisted"`: o app **não acessa** a plataforma; gera links de busca prontos para abrir no navegador e oferece "importar vaga" (colar link/texto). Usado onde a automação não é permitida. **Implementado na Etapa 6** fora do contrato `Connector`: `assisted/links.py` (links) e `assisted/importer.py` (importação → mesma análise do pipeline via `IntelService.ingest_one`, versão oficial via `SearchEngine.fetch_board`). Ver `docs/PLATFORMS.md`.

## 8. Atividade da vaga (resumo — detalhes em PLATFORMS.md §Validação)

Evidências coletadas por vaga, cada uma com peso e origem:
- Status HTTP final, redirecionamentos (redirecionar para busca/home = sinal de encerrada).
- Conteúdo do anúncio presente (título/empresa batem).
- Frases de encerramento ("vaga encerrada", "inscrições encerradas", "não está mais disponível", "position filled", …).
- Botão/formulário de candidatura presente.
- JSON-LD `JobPosting` (`datePosted`, `validThrough`).
- **ATS com API**: a vaga continua na listagem oficial da empresa ⇒ evidência direta.
- Idade do anúncio e presença em fonte oficial.

Mapeamento: evidência direta de candidatura aberta (API oficial / formulário ativo + data válida) → **Ativa confirmada**; página e candidatura disponíveis sem confirmação → **Provavelmente ativa**; inconclusivo → **Atividade não confirmada**; frase de encerramento / `validThrough` vencido / sumiu da API → **Expirada**; 404/410/redireciona para fora → **Link inválido**. Abrir a URL, sozinho, nunca basta para "ativa".

## 9. IA (removida em 12/12/2026)

- Foi implementada em 08/12 como "Analisar com IA" sob pedido na ficha da vaga (SDK `anthropic`, só o texto da vaga, só completava o que as regras não achavam; nunca rodou na busca). Nunca teve teste real.
- **Removida a pedido do autor em 12/12/2026:** custo zero e app mais enxuto no início; a nota de compatibilidade sempre foi 100% por regras, então a lista principal não muda. Saíram o pacote `ai/`, a rota `POST /api/opportunities/{id}/ai`, o painel da ficha, a opção `use_ai` das Preferências, o `ai_configured` do `/api/status` e a dependência `anthropic`. A tabela `ai_cache` foi apagada pela migração 0006.
- Para voltar um dia: o código está no histórico do Git (commit 19a8a35, "Etapa 6, item 7"). Uma opção barata seria um modelo pequeno (Haiku) só para vagas com campos "não informado".
- Enquanto isso, melhorar a extração = ampliar regras e dicionários (`intel/normalize.py`: `TECH_CATALOG`, padrões de nível/contrato) com exemplos reais em que a regra errou.

## 9b. Avisos e busca automática (v0.2.0)
- `intel/alerts.create_alerts` roda no fim de cada busca (`SearchEngine._create_alerts`, concluída ou interrompida): pega as vagas da execução com nota ≥ mínima, não bloqueadas, não encerradas, sem acompanhamento (ou "enviar") e ainda não avisadas (`db/notify_repo.candidates`), filtra pelas empresas seguidas (`company_boards.enabled`, nome normalizado igual ou prefixo por palavra) e grava um aviso por empresa. Falha aqui nunca derruba a busca (só log).
- `SearchEngine._auto_loop`: 90 s após abrir e depois a cada 10 min chama `maybe_auto_start`, que inicia uma busca se `auto_search_hours` > 0, já houve uma busca, nenhuma está ativa/pausada e a última começou há mais de N horas. Só com o app aberto (sem serviço do Windows nem tarefa agendada: app enxuto).
- A UI busca o contador (`GET /api/notifications`) a cada 30 s e ao trocar de tela; o snapshot da busca também traz `notifications_unread`.

## 9c. Importar currículo de arquivo (v0.2.0)
- `settings/resume_import.py`: extrai o texto (pypdf para PDF; zip + XML para .docx/.odt; utf-8/cp1252 para texto), separa seções por títulos conhecidos e lê por regras: tecnologias do `TECH_CATALOG` (nível só quando escrito ao lado, por item), idiomas, formação, experiências (cargo/empresa/datas), projetos, cursos. Nada sai do computador; o log só tem extensão e contagens. O resultado vira uma versão nova de currículo para revisão.

## 9d. Modo captura (v0.3.0)
- `capture/clipboard.py` lê o texto da área de transferência do Windows por ctypes (`GetClipboardSequenceNumber` para saber se mudou, sem ler à toa). `capture/service.py` (thread a cada 0,4 s só com o modo ligado): link copiado vira o link da vaga; texto com ≥ 2 marcadores de anúncio (requisitos, responsabilidades…) vira rascunho; `capture/parse.py` tira menus/rodapé e acha cargo/empresa/local por regras.
- Análise **sem gravar**: `normalize` → `fit.score` com o contexto atual → `dedupe.find_match`/`find_rejection` (já no app? já descartada?). Salvar usa o mesmo `ImportService` do "Importar vaga".
- A telinha é uma segunda janela do pywebview (`app.py: open_capture_window`, `on_top=True`, mesma ponte do token) carregando `/?view=capture`; fechar chama `capture.stop()`. No navegador de desenvolvimento a rota responde 409 e a UI abre uma aba pequena.
- Página de busca (lista + vaga aberta): o cargo é o mais próximo antes do cabeçalho da descrição ("Sobre a vaga"); a lista fica fora. Ignorar grava a vaga em `capture_ignored` (link ou empresa|cargo|cidade) para avisar se ela voltar.
- Por que é permitido: quem copia é o usuário, com o teclado, a página que ele mesmo abriu (uso pessoal, como copiar e colar). O app não acessa a plataforma, não navega sozinho e não lê a tela. Extensão de navegador e captura de tela foram descartadas (o contrato do LinkedIn proíbe copiar dados com plugins "ou qualquer outro meio"; captura de tela ainda veria tudo o que está aberto).

## 10. Segurança e privacidade

- Dados em `%LOCALAPPDATA%\JobRadar\` (permissão só do usuário do Windows). Campos sensíveis do perfil/currículo cifrados com **DPAPI** do Windows (ver D6). Exceção: os arquivos que o usuário anexa para enviar (`curriculos/`) ficam sem cifra, senão não dá para anexá-los nos sites; nomes e conteúdo nunca vão para o log.
- Logs passam por um filtro que remove nome, e-mail, telefone e texto do currículo.
- API local só escuta em `127.0.0.1`, porta aleatória e token por sessão (outros programas da máquina não conseguem chamar).
- Nenhuma senha de plataforma é pedida ou guardada. Nenhuma candidatura é enviada pelo app.
