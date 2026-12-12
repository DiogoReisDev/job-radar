# Job Radar — Plataformas e fontes

> Pesquisa feita em **07/12/2026** (Etapa 1). **Integrados (Etapa 6):** Greenhouse, Lever, Ashby e GitHub (automático); LinkedIn, Gupy, Indeed, Vagas.com, Catho, InfoJobs, GeekHunter e Remotar em modo assistido (links + importar vaga) — ver "Integrações em uso" logo abaixo.
> "Verificado" = conferido por requisição real nesta data. "Não verificado" = só documentação/terceiros.
> Regra: **robots.txt permitir não basta** — antes de ativar o modo automático de qualquer fonte, ler os Termos de Uso dela e registrar aqui o trecho relevante.

## Integrações em uso (Etapa 6)

### Greenhouse, Lever e Ashby — integradas em 07/12/2026 (`connectors/ats.py`)

| ATS | Requisição usada | Teste real (07/12/2026) | robots.txt |
|---|---|---|---|
| Greenhouse | `GET boards-api.greenhouse.io/v1/boards/{quadro}/jobs?content=true` (1 requisição por quadro, todas as vagas) | 200 com vagas em stone (159), quintoandar (95), vtex (30), ebanx (41), c6bank (173), inter (81), xpinc (110), btgpactual (230), gympass (73), wildlifestudios (13), agibank (103), rdstation (1). `nubank` existe com 0 vagas. Quadro inexistente = 404. | `Disallow: /embed/` (a API não é afetada) |
| Lever | `GET api.lever.co/v0/postings/{quadro}?mode=json&skip=N&limit=100` (pagina de 100 em 100, até 20 páginas) | 200 com vagas em ciandt (100) e neon (8). | `Allow: /`, `Crawl-delay: 1` (respeitado pelo cliente HTTP) |
| Ashby | `GET api.ashbyhq.com/posting-api/job-board/{quadro}?includeCompensation=true` | 200 com vagas em nubank (97; 37 no Brasil). Vaga com `isListed=false` é ignorada. | **responde 401** — ver exceção abaixo |

- **Exceção de robots da Ashby:** o `robots.txt` de `api.ashbyhq.com` responde 401 (não existe arquivo público). Pela RFC 9309, 4xx "indisponível" permite o acesso, mas o cliente HTTP trata 401/403 no robots como "proibido" por segurança. Como a própria Ashby documenta esse endpoint como **API pública para listar vagas** ([doc oficial](https://developers.ashbyhq.com/docs/public-job-posting-api)), o host está na lista explícita `OFFICIAL_PUBLIC_API_HOSTS` em `net/http.py`. Só hosts de API pública documentada entram nessa lista; nenhum outro 401/403 é ignorado.
- **Filtro Brasil na coleta:** os quadros trazem vagas do mundo todo. Vaga com local claramente fora do Brasil (outro país conhecido e nenhum sinal de Brasil) não é gravada; remota sem país, ou com Brasil/UF/cidade brasileira, entra. No teste real: Greenhouse 602 de ~1.100, Lever 78 de 108, Ashby 37 de 97.
- **Atividade:** estar na listagem oficial da API confirma a vaga como ativa (`listing_confirms_active`). "Revalidar" consulta a API de novo: Greenhouse e Lever pelo id (404 = expirada); Ashby procura o id na lista do quadro (sumiu = expirada; quadro 404 = link inválido).
- **Descoberta do quadro** (`connectors/discovery.py`, botão **Descobrir** na tela Empresas): tenta até 4 identificadores derivados do nome nos três ATS (1 requisição cada) e para no primeiro com vagas. Só grava sozinho quando o identificador é o nome inteiro da empresa (ex.: "XP Inc." → `xpinc`); se for só parte do nome, mostra "Possível: …" com link para conferir e botão "usar". **Verificar** consulta o quadro gravado e marca a data.
- **Resultado da descoberta nas 16 empresas iniciais (07/12/2026):** encontradas XP (Greenhouse `xpinc`), BTG Pactual (Greenhouse `btgpactual`), Agibank (Greenhouse `agibank`), Nubank (Ashby `nubank`), CI&T (Lever `ciandt`). **Sem quadro nesses três ATS:** Accenture, Bradesco, BRQ, Deloitte, IBM, Itaú, Mercado Livre, PagBank, PwC, Santander, Serasa — ficam para Gupy / Workday / site próprio.
- **Sugestões:** a tela Empresas sugere quadros conferidos na mesma data (Stone, C6 Bank, Banco Inter, QuintoAndar, Gympass/Wellhub, EBANX, VTEX, Wildlife Studios, Neon).
- **Limite por plataforma:** o limite de 10 da lista principal vale por plataforma (Greenhouse, Lever, Ashby), não por empresa — várias empresas no Greenhouse dividem as 10 vagas; o resto fica na fila secundária.
- **Busca real de conferência (07/12/2026, banco de teste):** 825 vagas coletadas das três APIs. Revelou dois problemas, corrigidos no mesmo dia: (1) vagas fora de tecnologia com nota alta (classificador e senioridade recalibrados — ver `SCORING.md`); (2) deduplicação juntando vagas irmãs (ver "Deduplicação" abaixo). Depois da correção, a lista principal ficou só com vagas de tecnologia sem nível acima do perfil.

### GitHub (repositórios de vagas) — integrado em 07/12/2026 (`connectors/github.py`)
- **Requisição:** `GET api.github.com/repos/{repo}/issues?state=open&sort=created&direction=desc&per_page=100` (API REST oficial). Pull requests são ignorados; só issues criadas nos **últimos 60 dias** entram (issue antiga aberta quase sempre é vaga esquecida). Próxima página só se a anterior estava cheia e toda recente (máx. 5).
- **Repositórios (teste real em 07/12/2026, issues abertas dos últimos 60 dias):** backend-br/vagas 19, soujava/vagas-java 10, frontendbr/vagas 8, react-brasil/vagas 8, dotnetdevbr/vagas 3. Fora: qa-brasil, androiddevbr, phpdevbr (parados desde 2023), CocoaHeadsBrasil (1 vaga recente, no México), python-brasil/vagas (não existe).
- **Busca real:** 48 vagas em 6 requisições → 41 únicas (a mesma vaga divulgada em vários repositórios foi juntada). Vagas de fora do Brasil ("[Cidade do México, México]") são descartadas na coleta, como nos ATS.
- **Leitura do título:** "[Local] Cargo na/@ Empresa"; colchete no fim que não é local é a empresa ("… [Beyond Soluções]"). Local também vem dos rótulos (só modalidade ou cidade reconhecível — "ASP" e "CI/CD" não são local). Os rótulos vão para a descrição ("Rótulos no GitHub: Júnior, CLT, Remoto") e alimentam nível e contrato.
- **Atividade:** issue aberta na listagem = ativa; "Revalidar" consulta a issue (fechada = expirada; 404 = link inválido).
- **Cota:** sem token, 60 consultas/hora por IP; com `GITHUB_TOKEN` (só leitura, no `.env`) 5.000. Quando a cota acaba a API responde 403 com `x-ratelimit-remaining: 0`: o app mostra "a cota de consultas acabou. Libera às HH:MM" (erro `RateLimited`), **não** "bloqueada". O `robots.txt` de `api.github.com` responde 403 nessa situação, por isso o host está em `OFFICIAL_PUBLIC_API_HOSTS`.
- **Limitação vista:** anúncios que juntam várias vagas numa issue ("13 vagas internacionais") viram uma vaga só; a confiabilidade baixa (empresa não identificada) sinaliza.

### Gupy — modo assistido (decidido em 07/12/2026)
- **Não há API pública.** O portal (`portal.gupy.io`) usa uma API interna sem documentação (`employability-portal.gupy.io`, só acessível de dentro da própria infraestrutura/CORS); o endpoint citado por terceiros (`portal.api.gupy.io/api/v1/jobs`) responde 404.
- **robots.txt** do portal libera tudo, mas **os Termos de Uso** (versão de 01/07/2026, seção de proibições à pessoa candidata e "aos Usuários em geral") proíbem "agregar, copiar ou duplicar partes do Gupy Recrutamento e Seleção". Coleta automática seria exatamente isso → **modo assistido**. As páginas `<empresa>.gupy.io` são da mesma plataforma e seguem a mesma regra.
- Termos: https://www.gupy.io/termos-de-uso-recrutamento-e-selecao-candidatos

### Modo assistido — links de busca e "Importar vaga" (07/12/2026)
Tela **Outras plataformas**. O app **não faz nenhuma requisição** a essas plataformas — nem para buscar, nem para conferir uma vaga ("Revalidar" numa vaga cuja fonte principal é assistida só explica isso).
- **Links de busca** (`assisted/links.py`): termos do perfil × cidades do perfil + remoto. Formatos conferidos abrindo um link de cada no navegador em 07/12/2026:

| Plataforma | Formato | Conferido |
|---|---|---|
| Gupy | `portal.gupy.io/job-search/term=…&city=…&state=…` · remoto `&workplaceTypes[]=remote` | Sim (resultados filtrados por cidade e "Home Office") |
| Indeed | `br.indeed.com/jobs?q=…&l=Cidade, UF&fromage=7&radius=50` · remoto `l=Remoto` | Sim (`radius=50` conferido em 12/12/2026: o filtro "Distância" aparece ativo) |
| Vagas.com | `vagas.com.br/vagas-de-{termo}-em-{cidade}` · `-home-office` | Sim |
| Catho | `catho.com.br/vagas/{termo}/{cidade}-{uf}/` · `/home-office/` | Sim |
| InfoJobs | `infojobs.com.br/vagas-de-emprego-{termo+}-em-{cidade},-{uf}.aspx` · `-trabalho-home-office.aspx` | Sim (formato tirado dos links da própria página) |
| Remotar | `remotar.com.br/search/jobs?q=…` (só remotas) | Sim |
| GeekHunter | `geekhunter.com/pt/vagas` (lista pública; não aceita termo no link) | Sim |
| LinkedIn | `linkedin.com/jobs/search/?keywords=…&location=…&distance=25&f_E=1,2&f_TPR=r604800` · remoto `f_WT=2` (sem `distance`) | **Não** com resultados: o LinkedIn respondeu 429 e pediu login ao navegador de teste. Formato público conhecido; abre no navegador do usuário. |

- **Importar vaga** (`assisted/importer.py`, `POST /api/assisted/import`): o usuário cola link + texto (cargo, empresa, local opcionais; sem cargo, usa a 1ª linha do texto). A fonte vem do domínio do link (LinkedIn, Gupy, Indeed…; site desconhecido = fonte "manual"). A vaga passa pela mesma análise (normalização, deduplicação, notas). Depois:
  - se a empresa está na tela Empresas com quadro Greenhouse/Lever/Ashby, o app consulta esse quadro pela API oficial e procura a mesma vaga (mesmas palavras no título, mesmos números, local compatível). Achando, a versão oficial vira o link principal e a vaga fica **ativa (confirmada)**. Teste real: link de teste do LinkedIn com "Cientista de Dados" da XP → achada no Greenhouse `xpinc`, juntada à oportunidade que já existia; só o Greenhouse foi consultado;
  - sem versão oficial: vaga de plataforma assistida fica "não verificada" com a explicação; link do Greenhouse/Lever/Ashby/GitHub é conferido pela API; link de site de empresa é conferido abrindo a página (com robots.txt).

### Item 5 — plataformas brasileiras de vagas e estágio (07/12/2026)
Para cada uma: robots.txt **e** Termos de Uso lidos antes de decidir. Robots liberar não basta.

| Fonte | Termos (lidos em 07/12/2026) | Decisão |
|---|---|---|
| **Programathor** | Termos de Serviço (programathor.com.br/terms) não proíbem acesso automatizado nem cópia de vagas. robots.txt bloqueia só /admin/, /user/, /users/, /company/. | **auto** (`connectors/programathor.py`) |
| **Nube** | "Política de Uso e Privacidade de Dados do Portal" não proíbe acesso automatizado. robots.txt bloqueia só áreas de gestor. | **auto** (`connectors/nube.py`) |
| **CIEE** | O link "Termos de uso" do portal leva à Política de Privacidade, que não proíbe acesso automatizado. robots.txt do portal bloqueia só a busca interna; api.ciee.org.br não tem robots.txt (404). | **auto** (`connectors/ciee.py`) |
| **Trampos** | Termos (trampos.co/legal/termos-uso-condicoes-legais): "cópias mediante tecnologias de buscador tipo Robot/Crawler … está expressamente proibido". | **assisted** |
| **Coodesh** | Termos (coodesh.com/terms), item 10: proíbe "utilizar bots, scripts ou meios automatizados para acessar os Serviços sem autorização prévia". | **assisted** |
| **Cia de Estágios** | Termos (ciadeestagios.com.br/termos-de-uso/): o usuário se compromete a não usar o conteúdo do site "em qualquer meio, sendo estes: redes sociais, plataformas…" sem conhecimento prévio da empresa. | **assisted** |

**Programathor** (`connectors/programathor.py`)
- Lista pública `/jobs` e `/jobs/page/N` (HTML; cartão com empresa, local, nível, contrato, tecnologias). Para vaga que não é Sênior, abre a página da vaga e lê o JobPosting (schema.org: descrição, datePosted, validThrough). Sênior entra só com os dados da lista (a nota bloqueia Sênior de qualquer forma).
- **Teste real (07/12/2026):** 38 vagas em 3 páginas (17 Sênior, 15 Pleno, 6 Júnior), 25 requisições, 26 s. Validação: vaga aberta → ativa confirmada ("vale até 02/01/2027" + botão de candidatura); vaga inexistente → 404 → link inválido.
- Observação: a maioria das vagas é PJ (vai para a fila secundária, porque PJ não está nos contratos do perfil).

**Nube** (`connectors/nube.py`)
- O painel público de vagas é montado pelo navegador a partir de dois endereços JSON do portal, sem login: `/api/portal/buscar_listagem_vagas?offset=0&limite=10000` (a lista inteira, ~2.900 vagas, ~3 MB, 1 requisição) e `/api/portal/buscar-detalhes-vaga/json?id_vaga=…&titulo=…` (detalhe com JobPosting). **Não são APIs documentadas**: se o formato mudar, a fonte termina com erro dizendo isso.
- Só estágio de área de tecnologia (área da vaga: tecnologia, informática, sistemas, computação, dados…) vira requisição de detalhe; aprendiz fica de fora (contrato de aprendizagem, fora dos contratos do perfil).
- O Nube esconde a empresa na maioria das vagas (só as "em destaque" mostram); o título vira "Estágio em <área> (cód. N)" — o código separa vagas iguais da mesma área.
- **Teste real (07/12/2026):** 25 estágios de TI em 27 requisições, 27 s. Validação: vaga aberta → ativa confirmada (validThrough). Código inexistente → o portal responde **HTTP 500** → fica "não confirmada" (500 também pode ser falha passageira).

**CIEE** (`connectors/ciee.py`)
- A página "Quero uma vaga" monta a vitrine a partir de `api.ciee.org.br/vagas/vitrine-vaga/publicadas` (sem login; paginação e filtro `idAreaProfissional`). Áreas de tecnologia conferidas em `api.ciee.org.br/core/professional-area`: só **Informática** (id 18, superior) e **Informática - TÉC.** (id 53, técnico).
- A vitrine não traz cargo nem data de publicação: título "Estágio em Informática (cód. N)"; descrição = ramo da empresa + atividades + requisitos (semestres) + bolsa + horário + benefícios. Link = `portal.ciee.org.br/quero-uma-vaga/?codigoVaga=N` (o mesmo que o portal compartilha); candidatura em `ciee.app` (login do usuário).
- Validação: a mesma lista com `codigoVaga=N` (o detalhe por código exige login) — aparece = ativa confirmada; não aparece = expirada.
- **Teste real (07/12/2026):** 55 vagas (38 superior + 17 técnico) em 3 requisições, 2 s. Validação conferida com vaga real (ativa) e código falso (expirada).

**Busca real pelo app (07/12/2026, banco de teste, só as 3 fontes):** 118 vagas coletadas → 118 únicas (nenhuma junção indevida; as várias vagas "Estágio em Informática" da mesma empresa ficaram separadas pelo código). Ver a calibragem em `docs/SCORING.md`.

**Links assistidos novos** (conferidos no navegador em 07/12/2026):

| Plataforma | Formato | Conferido |
|---|---|---|
| Trampos | `trampos.co/oportunidades/?tr=…&lc=Cidade` · remoto sem `lc` | Sim ("2 vagas de python em São Paulo"). `lc=Home office` travou a busca do site ("Buscando vagas…"), por isso remoto vai sem local. |
| Coodesh | `coodesh.com/jobs?search=…` (só termo; local e nível pelos filtros da página) | Sim |
| Cia de Estágios | `ciadeestagios.com.br/vagas-de-estagio/#vagas` (lista; não aceita termo no link) | Sim |

### Item 6 — vagas remotas internacionais, Workday e buscador (08/12/2026)

**Himalayas — integrado em 08/12/2026** (`connectors/himalayas.py`)
- Termos (himalayas.app/terms, lidos em 08/12/2026): a cláusula 30 proíbe robôs/raspagem do **site**; as cláusulas 30A e 113 liberam a **API pública** em uso pessoal ou comercial, sem pedir autorização, com condições: candidatura pelo `applicationLink` da API, Himalayas identificado como fonte com link para a vaga, respeitar limites e tirar vagas expiradas. O app cumpre: link e candidatura vão para o Himalayas, a fonte aparece como "Himalayas (remotas)" e a validação usa só a API.
- Endpoint: `GET himalayas.app/jobs/api/search?q=<termo>&country=BR&seniority=Entry-level&ai_training=hide`. `country=BR` já inclui as vagas "worldwide" abertas a quem mora no Brasil (restrição de país e de fuso conferida pela própria API).
- **robots.txt:** bloqueia `/jobs/*?page=` e `/jobs*&page=`, o que também pega a paginação da API. Por isso o app pede só a 1ª página (até 20 vagas, por relevância) de cada termo do perfil, sem o parâmetro `page`. "Júnior/Jr" sai do texto (o nível já vai no filtro).
- Validação: busca pela empresa (`company=<slug>&q=<título>`); a vaga aparece = ativa confirmada (com `expiryDate`); não aparece = expirada; página cheia sem ela = não confirmada (a próxima página o robots não deixa pedir).
- **Teste real (08/12/2026):** 23 termos do perfil = 23 requisições, 24 s, **38 vagas únicas** (30 só Brasil, 6 Brasil e outros países, 2 qualquer país) — a maioria júnior/estágio de empresas brasileiras (Starta, VExpenses, Magazine Luiza, BIP, MJV, Domvs…). Validação: vaga real → ativa confirmada ("válida até 2027-02-01"); link inexistente → expirada. **Busca completa pelo app (08/12/2026, banco de teste, só Himalayas + demonstração):** 38 coletadas → 38 únicas → **10 na lista principal** (notas 75–87: Trainee de QA na MJV, Back-End Laravel Júnior na VExpenses, Back End Júnior na Starta, estágio de automação na TAGNA…) e 28 na fila secundária (13 boas só pelo limite de 10 por plataforma; 5 por contrato PJ/temporário; 10 fora de tecnologia ou abaixo da nota mínima). Nenhuma junção indevida.

**Remotive — descartado (08/12/2026):** a API gratuita devolve só **14 vagas no total** (atrasadas 24 h), das quais 2 seriam de interesse; o aviso legal da API pede no máximo 4 consultas por dia. Não compensa.

**Workday — não integrado (08/12/2026): bloqueia acesso automático.**
- Empresas da lista com site Workday (achadas pelo robots.txt de `<empresa>.wdN.myworkdayjobs.com`): **Accenture** (`accenture.wd103`/AccentureCareers, 154 vagas no Brasil), **PwC** (`pwc.wd3`, vários sites) e **Santander** (`santander.wd3`/SantanderCareers). As demais não usam Workday (ou não foi achado).
- Termos lidos: Accenture (accenture.com/en/support/terms-of-use) proíbe copiar sem consentimento, mas permite "one copy … on any single computer solely for your personal, non-commercial use"; Santander (santander.com.br/hotsite/termodeuso) proíbe uso "para fins comerciais" sem consentimento; PwC (pwc.com.br/pt/legal-disclaimer.html) não restringe. Nenhum proíbe robôs; o robots.txt dos três libera os sites de carreira.
- **Mas** o endpoint JSON do Workday (`POST /wday/cxs/<empresa>/<site>/jobs`, não documentado) responde **HTTP 429 com desafio do Cloudflare** ("Security Check — Enable JavaScript and cookies", cabeçalho `cf-mitigated: challenge`) para o cliente do app: PwC e Santander já na 1ª requisição; Accenture depois de 3. É proteção anti-robô por impressão digital do cliente — passar por ela seria contornar mecanismo de proteção, o que o projeto proíbe. Vagas dessas empresas entram por **Importar vaga** (link do Workday colado pelo usuário).
- Efeito no app: o cliente HTTP agora trata 429 com desafio anti-robô como **bloqueio** (fonte pausada, sem nova tentativa), não como "diminua o ritmo".

**Buscador (D4) — implementado em 08/12/2026, NÃO testado com requisição real (falta a chave)** (`connectors/search_discovery.py`)
- Provedor: Brave Search API (`GET api.search.brave.com/res/v1/web/search`, cabeçalho `X-Subscription-Token`), chave própria do autor em `SEARCH_API_KEY` (e `SEARCH_API_PROVIDER=brave`) no `.env` da pasta de dados ou da raiz do repositório. **Sem chave, a fonte nem aparece na busca.**
- 3 consultas por busca, uma por ATS: `site:greenhouse.io` / `site:jobs.lever.co` / `site:jobs.ashbyhq.com` + níveis do perfil (estágio/júnior/trainee) + cargos do perfil sem o nível + `(Brasil OR Brazil OR remoto)`, resultados do último mês (`freshness=pm`). Nenhum dado pessoal na consulta (nem cidade).
- Dos links achados sai só o **quadro** da empresa (até 8 novos por ATS); quadros já na tela Empresas ficam de fora. As vagas vêm da API oficial do ATS pelos mesmos conectores de `ats.py` (filtro de Brasil, validação oficial). Quadro que não existe mais (404) é ignorado.
- Chave recusada (401/403) → a fonte termina com "confira SEARCH_API_KEY no .env".
- **Falta:** teste real quando houver chave (conferir formato da resposta, quantos quadros novos aparecem e a cota gasta).

## Modos de integração

- **auto** — o app consulta sozinho, por API pública/documentada ou páginas públicas permitidas, com limite de requisições.
- **assisted** — o app **não acessa** a plataforma. Gera links de busca prontos (termos × local × filtros) para abrir no navegador, e oferece "Importar vaga": o usuário cola o link e/ou o texto. O app então tenta achar a **versão oficial** da vaga (ATS/site da empresa) e valida por lá.
- **manual** — só importação manual.

## Situação por fonte

| # | Fonte | Prior. | O que foi encontrado | Modo proposto |
|---|---|---|---|---|
| 1 | LinkedIn Jobs | 1 | robots.txt: `User-agent: * / Disallow: /` e aviso explícito de que acesso automatizado sem permissão é proibido (verificado). API de vagas só para parceiros e não aceita novas parcerias (doc. Microsoft). | **assisted** |
| 2 | Gupy | 1 | robots.txt do portal libera tudo (verificado). Endpoint público do portal citado por terceiros (`portal.api.gupy.io/api/v1/jobs`) **respondeu 404** hoje — precisa ser redescoberto. Páginas de carreira por empresa (`<empresa>.gupy.io`) são públicas. | **assisted** (07/12/2026: Termos proíbem agregar/copiar; sem API pública — ver "Gupy — modo assistido") |
| 3 | Indeed Brasil | 1 | robots.txt permite listagens para `*` (verificado), mas os Termos do Indeed regem acesso por API/robôs e não confirmei permissão para coleta. API de busca pública (Publisher) não encontrada. | **assisted** até ler os Termos |
| 4 | Vagas.com | 1 | robots.txt bloqueia `/vagas/pesquisas` e `/api/` (verificado); tem sitemap. | **assisted**; avaliar sitemap + página da vaga após ler Termos |
| 5 | GeekHunter | 1 | robots.txt bloqueia `/candidates` (área do candidato); modelo é por perfil, exige login. | **assisted** |
| 6 | Programathor | 1 | robots.txt bloqueia só admin/usuário/empresa; tem sitemap (verificado). | **auto** — integrado em 07/12/2026 (Termos não proíbem) |
| 7 | Trampos | 2 | robots.txt libera tudo exceto admin; sitemap (verificado). | **assisted** (07/12/2026: Termos proíbem robô/crawler) |
| 8 | Coodesh | 2 | robots.txt libera vagas; tem **`sitemaps/jobs.xml`** (verificado). | **assisted** (07/12/2026: Termos proíbem bots/meios automatizados sem autorização) |
| 9 | Remotar | 2 | Sem robots.txt (404). API pública não encontrada. | investigar; **assisted** por padrão |
| 10 | InfoJobs | 2 | robots.txt restringe páginas estáticas antigas. | **assisted** por padrão; validação mais rigorosa |
| 11 | Catho | 2 | robots.txt bloqueia `/buscar/vagas/` (verificado). | **assisted** |
| 12 | CIEE | 2 | robots.txt quase sem restrição. | **auto** — integrado em 07/12/2026 (vitrine pública) |
| 13 | Nube | 2 | robots.txt bloqueia só áreas de gestor; sitemap. | **auto** — integrado em 07/12/2026 |
| 14 | Cia de Estágios | 2 | WordPress, robots.txt padrão; sitemap. | **assisted** (07/12/2026: Termos restringem uso do conteúdo em outras plataformas) |

### Prioridade 3 — ATS e páginas de carreira (melhor fonte técnica)

| ATS | Acesso | Situação |
|---|---|---|
| **Greenhouse** | `GET boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` — API pública documentada pelo próprio Greenhouse, leitura sem autenticação. | **Integrado em 07/12/2026** (ver "Integrações em uso"). |
| **Lever** | `GET api.lever.co/v0/postings/{empresa}?mode=json` (há também host `api.eu.lever.co`, não usado). | **Integrado em 07/12/2026**. robots.txt `Allow: /`, `Crawl-delay: 1`. |
| **Ashby** | `GET api.ashbyhq.com/posting-api/job-board/{nome}` — doc oficial da Ashby. | **Integrado em 07/12/2026** (exceção de robots documentada acima). |
| **Gupy (por empresa)** | página pública `<empresa>.gupy.io` | Mesmos Termos do portal → modo assistido. |
| **Workday** | endpoint JSON usado pelo próprio site de carreira (`/wday/cxs/...`). Não é API documentada. | Avaliar caso a caso; só se os Termos da empresa permitirem. |
| SmartRecruiters, Workable | APIs públicas de postagens (a confirmar). | Não verificado. |

Lista inicial de empresas (editável em Configurações → Empresas): Bradesco, Itaú, Santander, BTG Pactual, XP Inc., Nubank, PagBank, Serasa Experian, Agibank, Mercado Livre, IBM, Accenture, Deloitte, PwC, CI&T, BRQ. Para cada uma, a Etapa 6 descobre qual ATS usa e o identificador do quadro — e marca `verified_at` só depois de uma consulta real funcionar.

### Prioridade 4 — Comunidades

| Fonte | Acesso | Situação |
|---|---|---|
| GitHub `backend-br/vagas`, `frontendbr/vagas` (e outros a mapear: QA, Python, React) | **API oficial do GitHub** (issues abertas, rótulos de nível/modalidade). Sem token: 60 req/h; com token pessoal só-leitura: 5000 req/h. | Repositórios confirmados por busca. Issue fechada = vaga encerrada (evidência direta). |
| Vagas remotas internacionais (aceitam Brasil) | Himalayas: API pública liberada pelos Termos. Remotive: só 14 vagas na API grátis. | **Himalayas auto** — integrado em 08/12/2026; Remotive descartado. |

### Descoberta por buscador (proposta — D4)
Uma API de busca oficial (ex.: Brave Search API ou Google Programmable Search) com consultas como `site:gupy.io "desenvolvedor" "júnior" Barueri` ou `site:jobs.lever.co ...` descobre vagas e quadros de ATS de empresas que não estão na lista. Exige chave própria (gratuita até certo limite). Resultado de buscador é só descoberta: a vaga sempre é validada na página oficial.

## Regras para todo conector
- Todo acesso passa pelo cliente HTTP central (limite por host, robots.txt, cache, User-Agent honesto, sem cookies de conta).
- 401/403/CAPTCHA/desafio anti-bot ⇒ fonte vira `bloqueada`, sem nova tentativa e sem contorno; aparece na tela.
- Fonte fora do ar ⇒ `erro` com mensagem clara; as outras seguem.
- Nunca inventar resultado. Dados fictícios só em `tests/fixtures/`, marcados como `TESTE`.
- Ao integrar uma fonte: atualizar esta tabela com data, modo, o que foi testado e limitações.

## Validação de atividade (detalhe)

> **Implementado na Etapa 4** em `intel/liveness.py`. Antes da checagem a vaga fica `pendente`; vagas que não podem ir à lista principal ficam `nao_verificada` (não gastam requisição). Bloqueio/403/robots durante a validação viram `nao_confirmada` (sem contorno) e não param a coleta. Conectores podem especializar `validate()`; os de demonstração simulam o estado sem rede.

Ordem de checagem (para na primeira evidência decisiva):
1. **API oficial do ATS** lista a vaga → `ativa_confirmada`. Sumiu da API que antes a listava → `expirada`.
2. **Requisição à URL oficial** (GET com cache/ETag):
   - 404/410, DNS inválido, redireciona para domínio sem relação → `link_invalido`.
   - Redireciona para busca/home/"vagas" genérico → `expirada` (sinal forte).
   - Texto com frase de encerramento (lista em `intel/liveness_phrases.py`, PT/EN) → `expirada`.
   - JSON-LD `validThrough` no passado → `expirada`; no futuro + formulário ativo → `ativa_confirmada`.
   - Conteúdo da vaga presente + botão/formulário de candidatura → `provavelmente_ativa`.
   - Conteúdo presente sem candidatura visível, ou página bloqueada (403/CAPTCHA) → `nao_confirmada`.
3. Idade: vaga sem data, vista pela primeira vez há > 45 dias e sem confirmação oficial ⇒ no máximo `nao_confirmada`.

Curtidas/visualizações/comentários nunca contam. Ausência de movimento não torna a vaga falsa.

**Cache:** resultado guardado por URL. TTL padrão: `ativa_confirmada` 24 h, `provavelmente_ativa` 12 h, `nao_confirmada` 6 h, `expirada`/`link_invalido` 7 dias (rechecar só se a vaga reaparecer numa fonte). Revalida na hora se a fonte mostrar mudança (novo `last_seen`, ETag diferente, descrição com hash diferente). Botão "revalidar agora" ignora o cache.

## Deduplicação (detalhe)

> **Implementado na Etapa 4** em `intel/dedupe.py` (níveis 1–4; similaridade com rapidfuzz `token_set_ratio` + simhash de 64 bits). Regras extras para não juntar errado: números diferentes no título ("Analista 2" × "3"), senioridade diferente ou cidades diferentes nunca juntam. Comparação com descartadas/`rejection_fingerprints` entra com a Etapa 5 (quando existir "descartar").
>
> **Calibrado com vagas reais em 07/12/2026.** Na primeira busca real, 52 vagas do Greenhouse foram juntadas; 31 dos 34 grupos eram vagas DIFERENTES da mesma empresa ("Mobile iOS" × "Mobile Android", "(Java)" × "(C#)", a mesma vaga comercial em 10 cidades). Correções: (a) a similaridade exige **as mesmas palavras** no título (fora artigos/preposições) — `token_set_ratio` sozinho aceita um título que "contém" o outro; (b) local comparado pela cidade reconhecida ou, se não houver, pelo 1º trecho do local ("Natal" × "Cuiabá"), também no fingerprint; (c) o título normalizado só remove parênteses de ruído ("(a)", "(Remoto)"), não "(C#)"; (d) "Campinas, São Paulo, Brasil" agora é Campinas (o 2º trecho é o estado). Reprocessando as mesmas 602 vagas: 6 junções, todas republicações reais (mesmo título e local, id novo ou grafia "PL"/"Pleno").

Níveis, do mais forte ao mais fraco:
1. **Mesmo ID** — (fonte, id na fonte) ou ID do ATS extraído da URL (ex.: id Greenhouse/Gupy aparece em links de agregadores).
2. **Mesma URL canônica** — sem parâmetros de rastreamento (`utm_*`, `ref`, `trk`, `refId`…), minúsculas no host, sem barra final; redirecionamentos seguidos e guardados.
3. **Fingerprint** — `empresa_norm | título_norm | cidade` (normalização: sem acentos, minúsculas, remove "Ltda/S.A.", remove marcadores como "(remoto)", "- SP", nível padronizado "jr"→"junior").
4. **Similaridade** — mesma empresa_norm + `token_set_ratio(título) ≥ 90` + simhash da descrição com distância ≤ 6 + datas a até 30 dias. Casos entre o limite "certo" e "duvidoso" vão para a IA (se disponível) ou ficam separados (preferir não juntar a juntar errado).

Ao juntar: uma `opportunity`, várias `postings`. Link de candidatura escolhido nesta ordem: ATS/site oficial > plataforma da empresa > board especializado > agregador.

Histórico: toda vaga nova é comparada também com `rejection_fingerprints` e com oportunidades já marcadas; descartada não volta à lista principal (aparece só em "Descartadas", com aviso "republicada").
