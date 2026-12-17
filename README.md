# Job Radar

**Seu radar pessoal de vagas de estágio, trainee e júnior em tecnologia.** Um app gratuito para Windows que procura
vagas em várias fontes ao mesmo tempo, joga fora as repetidas, encerradas e incompatíveis, e diz **o quanto cada vaga
combina com você, explicando o porquê**. Depois, ajuda a acompanhar cada candidatura até o fim.

Tudo roda no seu computador: sem conta, sem assinatura, sem inteligência artificial paga e sem enviar seus dados
para ninguém.

![Lista de vagas com nota de compatibilidade (dados fictícios de demonstração)](docs/img/busca.jpg)

<sub>As imagens desta página usam o modo demonstração, com vagas e empresas fictícias marcadas [TESTE].</sub>

---

## Por que ele existe

Procurar o primeiro emprego em tecnologia costuma ser assim: dez abas abertas, a mesma vaga aparecendo em cinco
sites, anúncio "júnior" pedindo cinco anos de experiência, vaga que já fechou faz meses e uma planilha para lembrar
onde você já se candidatou. Sobra pouco tempo para o que importa, que é escolher bem e caprichar na candidatura.

O Job Radar faz a parte chata:

- **Junta várias fontes num lugar só** e roda a busca em paralelo, com o progresso de cada fonte na tela.
- **Tira o lixo**: vaga repetida em vários sites vira uma só, vaga encerrada sai, vaga que você já descartou não volta.
- **Separa o que vale a pena**: cada vaga ganha uma nota de 0 a 100 de compatibilidade, com os motivos por escrito.
- **Organiza o processo**: status de cada candidatura com data e hora, links de acompanhamento e observações.

O resultado é menos tempo rolando listas e mais tempo nas vagas que realmente combinam com você.

## O que ele faz

| | |
|---|---|
| 🔎 **Busca em várias fontes** | Ao mesmo tempo, com progresso por fonte. Dá para pausar, continuar ou interromper; se fechar o app no meio, ele retoma de onde parou. |
| 🧹 **Limpa a lista** | Junta a mesma vaga publicada em lugares diferentes, reconhece vagas já vistas ou descartadas e confere se o anúncio ainda está aberto. |
| 🎯 **Nota de compatibilidade (0–100)** | Compara a vaga com o seu perfil e currículo: área, tecnologias, senioridade, local, formação, idioma e contrato. Cada item mostra quantos pontos deu e por quê. |
| 🛡️ **Nota de confiabilidade (0–100)** | Separada da compatibilidade: fonte oficial, empresa identificada, data de publicação, se a vaga parece ativa. |
| 📋 **Lista principal enxuta** | No máximo 10 vagas por plataforma na lista principal; o resto vai para uma fila secundária, sem sumir. |
| ✅ **Candidaturas** | Status (enviar, enviada, sem interesse, arquivada) com histórico de datas, link de acompanhamento, observações, contadores, filtros e busca por texto. |
| 📄 **Currículos** | Várias versões, importando PDF, Word (.docx), OpenDocument (.odt) ou texto. A leitura é feita no seu computador. |
| 📨 **Qual currículo enviar** | Tem um currículo para cada área? Anexe o arquivo de cada um e o app indica qual mandar em cada vaga, com o motivo. |
| 🏢 **Empresas que você segue** | O app acha o site de vagas oficial da empresa e avisa num sininho 🔔 quando aparece vaga compatível. |
| ⏰ **Busca automática** | Com o app aberto, refaz a busca a cada N horas (padrão: 12). |
| ⧉ **Modo captura** | Para LinkedIn, Gupy, Indeed e outros sites que não permitem robôs: você copia a vaga e vê a nota na hora (explicado abaixo). |

## Diferenciais

- **Explica cada nota.** Nada de "87% de match" sem explicação: você vê, item por item, de onde vieram os pontos e o
  que faltou ("Você tem 1 de 3 tecnologias pedidas", "Pede 3 ano(s) de experiência; seu limite é 2").
- **Não inventa nada sobre você.** Só conta como sua uma tecnologia que está no seu currículo, no nível que você
  declarou. Palavra-chave de interesse ajuda a buscar, mas não vira competência.
- **Feito para quem está começando.** Penaliza vaga "júnior" que pede experiência demais, separa infraestrutura e
  suporte de desenvolvimento quando essa não é a sua área e entende estágio, trainee e júnior.
- **Respeita as plataformas.** Só acessa automaticamente fontes que permitem isso (APIs públicas e páginas liberadas).
  Nas outras, quem abre e copia é você, então o app nunca coloca sua conta em risco.
- **Nunca se candidata por você.** Você abre o anúncio e se candidata no site. O app só organiza.
- **Privado de verdade.** Perfil, currículos e observações ficam cifrados no seu computador (só o PDF que você anexa
  para enviar fica sem cifra, numa pasta local). Não há servidor, conta nem coleta de dados.
- **Custo zero.** Sem assinatura e sem IA paga: as notas vêm de regras locais. Chaves de API extras são opcionais.

## Modo captura

Sites como LinkedIn, Gupy e Indeed **proíbem robôs** nos Termos de Uso, então o Job Radar não entra neles. Para não
deixar essas vagas de fora, existe o **modo captura**: uma janelinha que fica por cima das outras e lê só o que **você**
copia.

<img src="docs/img/modo-captura.jpg" alt="Janelinha do modo captura mostrando nota 86 e os motivos (vaga fictícia)" width="320" align="right">

**Como usar:**

1. No Job Radar, clique em **⧉ Modo captura** (barra lateral). A janelinha abre no canto da tela.
2. No navegador, abra uma vaga que você encontrou.
3. Clique no texto da vaga e aperte **Ctrl+A** e depois **Ctrl+C** (selecionar tudo e copiar).
4. Em cerca de um segundo a janelinha mostra a **nota**, os **motivos**, as tecnologias que você **tem** e as que
   **faltam**, **qual currículo enviar** (se você anexou mais de um), e avisa se a vaga **já está no app** ou se você
   **já tinha descartado**.
5. Para guardar o link: clique na barra de endereço do navegador e aperte **Ctrl+L** e **Ctrl+C**.
6. Clique em **Salvar** (a vaga vai para *Candidaturas → Novas*) ou **Ignorar** (se a
   mesma vaga aparecer de novo, ele avisa).

Dá para abrir dez vagas em abas e passar por elas em poucos minutos: Ctrl+A, Ctrl+C, olhar a nota, salvar ou ignorar,
próxima aba.

**O que ele não faz:** não tira foto da tela, não lê o navegador, não navega sozinho e não acessa a plataforma. Só lê
a área de transferência enquanto a janelinha está aberta (fechar desliga), só aproveita texto com cara de anúncio de
vaga e **nunca salva nada sem você clicar em Salvar**. Se cargo, empresa ou local vierem errados, você corrige ali
mesmo e recalcula a nota.

<br clear="right">

## Como a nota funciona

<img src="docs/img/nota.jpg" alt="Ficha da vaga com a nota detalhada por item (vaga fictícia)" width="100%">

A nota de compatibilidade soma 8 itens:

| Item | Pontos |
|---|---|
| Área e atividade principal | 25 |
| Tecnologias obrigatórias (as que você tem no currículo, pelo nível) | 20 |
| Senioridade e anos de experiência pedidos | 15 |
| Local e modalidade (presencial, híbrido, remoto) | 15 |
| Diferenciais | 8 |
| Formação | 7 |
| Idioma | 5 |
| Contrato e salário | 5 |

Faixas: **85+ Excelente**, **70+ Boa**, **55+ Intermediária**. Alguns casos bloqueiam a vaga (sênior, cidade fora da
sua lista, contrato que você não aceita) e outros limitam a nota (vaga fora de tecnologia, área que você quer evitar).
A ordem da lista combina as duas notas: compatibilidade × 0,7 + confiabilidade × 0,3. Regras completas:
[`docs/SCORING.md`](docs/SCORING.md).

## Fontes

| Modo | Fontes | Como funciona |
|---|---|---|
| **Automático** | Greenhouse, Lever e Ashby (sites de vagas oficiais das empresas), GitHub (repositórios de vagas da comunidade), Programathor, Nube, CIEE, Himalayas e um buscador oficial (opcional, com chave própria) | O app lê as vagas por APIs públicas ou páginas que permitem acesso automático |
| **Assistido** | LinkedIn, Gupy, Indeed, Vagas.com, Catho, InfoJobs, GeekHunter, Remotar, Trampos, Coodesh e Cia de Estágios | Os Termos de Uso proíbem robôs (ou o site bloqueia). O app **não acessa**: monta links de busca com os seus cargos e cidades, e você traz a vaga pelo **modo captura** ou por **Importar vaga** |
| **Manual** | Qualquer outro site | Você cola o link e o texto em **Importar vaga** |

Quando a vaga vem de uma plataforma assistida, o app procura a **mesma vaga no site oficial da empresa** (quando ela
usa Greenhouse, Lever ou Ashby) para trazer o link de candidatura direto. Evidências e datas dos testes de cada fonte:
[`docs/PLATFORMS.md`](docs/PLATFORMS.md).

## Baixar e instalar

Requisitos: **Windows 10 ou 11 (64 bits)**. Não precisa de Python, Node nem de administrador.

1. Vá em **[Releases](https://github.com/DiogoReisDev/job-radar/releases)** e baixe o arquivo
   `JobRadar-Setup-X.Y.Z.exe` da versão mais recente.
2. Execute o instalador. Ele instala só para o seu usuário.
3. O instalador **não tem assinatura digital paga**, então o Windows pode mostrar "O Windows protegeu o computador".
   Clique em **Mais informações → Executar assim mesmo**.
4. O app usa o Microsoft Edge WebView2, que já vem no Windows atualizado. Se faltar, o instalador avisa e mostra onde
   baixar.

Para atualizar, rode o instalador da versão nova por cima (com o app fechado): seus dados ficam. Desinstalar não apaga
seus dados; o desinstalador mostra onde eles estão. Guia completo: [`docs/INSTALL.md`](docs/INSTALL.md).

Prefere gerar o instalador a partir do código? Veja [Para desenvolvedores](#para-desenvolvedores).

## Configurar (uns 5 minutos)

O app abre com o perfil **em branco** e um guia **"Comece por aqui"** mostrando o que falta. Enquanto uma parte estiver
vazia, ela não bloqueia nenhuma vaga: a nota só fica mais genérica.

1. **Perfil**
   - **Onde quer trabalhar:** cidades para presencial/híbrido e as modalidades que aceita (inclusive remoto no Brasil).
   - **Contrato e senioridade:** por exemplo estágio e CLT; estágio e júnior; e quantos anos de experiência no máximo.
   - **Áreas:** as que você quer (backend, software, Python, APIs, full stack, QA, RPA/automação, frontend no
     estágio) e as que prefere evitar (suporte, infraestrutura, redes, DevOps…).
   - **Cargos pesquisados:** o que digitar nas buscas. O botão **Adicionar todas as sugestões** preenche uma lista
     pronta, e você tira o que não serve.
2. **Currículos:** importe o seu currículo (PDF, Word, .odt ou texto), confira o que foi lido e ajuste o **nível de
   cada tecnologia**. É o que pesa nos 20 pontos de tecnologias.
3. **Preferências:** já vêm com valores padrão (nota mínima 55, até 10 vagas por plataforma, busca automática a cada
   12 horas). Mude só se quiser.
4. **Empresas (opcional):** siga as empresas que te interessam e clique em **Descobrir** para o app achar o site de
   vagas delas. Quando aparecer vaga compatível, o sininho avisa.
5. **Fontes:** ligue ou desligue cada fonte.
6. Na tela **Busca**, clique em **Iniciar busca**. Para as plataformas assistidas, use **Outras plataformas** e o
   **modo captura**.

**Chaves opcionais.** O app funciona sem nenhuma chave. Para ligar extras, crie o arquivo
`%LOCALAPPDATA%\JobRadar\.env` (modelo em [`.env.example`](.env.example)):

- `SEARCH_API_KEY` (Brave Search API, que tem crédito gratuito mensal): descobre sites de vagas de empresas novas.
- `GITHUB_TOKEN` (somente leitura): aumenta o limite de consultas aos repositórios de vagas.

Nunca compartilhe esse arquivo.

## No dia a dia

1. Abra o app (com ele aberto, a busca automática roda sozinha a cada 12 horas).
2. Veja a lista principal, ordenada pelas melhores vagas, e abra a **ficha** das que interessarem.
3. Gostou? Abra o anúncio, candidate-se no site e marque **Já me candidatei**. Não serve? **Não tenho interesse**:
   ela não volta, nem se for republicada.
4. Passe pelas plataformas assistidas com o **modo captura**.
5. Acompanhe tudo em **Candidaturas**, com filtros e contadores.

## Privacidade e limites

- Perfil, currículos, observações e links de acompanhamento ficam **só no seu computador**, cifrados com a proteção
  de dados do Windows (DPAPI) e ligados ao seu usuário.
- A exceção são os **arquivos de currículo** (PDF/Word) que você anexa para enviar: ficam na pasta
  `%LOCALAPPDATA%\JobRadar\curriculos` sem cifra, porque você precisa conseguir anexá-los nos sites.
- Nenhum dado pessoal é enviado a serviços externos. Os registros (logs) filtram nome, e-mail, telefone e links.
- O app **não guarda senhas** de plataformas, **não faz login** em sites e **não contorna** CAPTCHA, bloqueios ou
  limites de acesso.
- O app **não envia candidaturas**: isso é sempre com você.
- Vagas de demonstração são sempre marcadas **[TESTE]** e só existem no modo demonstração.

## Perguntas frequentes

**É grátis mesmo?** Sim. Código aberto (licença MIT), sem assinatura e sem IA paga.

**Funciona no Mac ou no Linux?** Ainda não. O app usa recursos do Windows (janela WebView2, cifragem DPAPI e área de
transferência).

**Minha conta do LinkedIn corre risco?** Não por causa do app: ele nunca acessa o LinkedIn. No modo captura, quem abre
a página e copia é você, como faria para colar a vaga numa planilha.

**Por que não busca direto no LinkedIn e na Gupy?** Porque os Termos de Uso dessas plataformas proíbem robôs. O app
segue essas regras e oferece o modo assistido e o modo captura no lugar.

**A nota é feita por IA?** Não. São regras locais e abertas (veja [`docs/SCORING.md`](docs/SCORING.md)), por isso
cada ponto tem explicação.

**Troquei de computador. E agora?** Os dados cifrados só abrem no mesmo usuário do Windows; no computador novo é
preciso preencher o perfil de novo.

## Para desenvolvedores

Requisitos: Windows, Python 3.13 e Node.js (LTS).

```powershell
cd engine; python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
cd ..\ui; npm install; npm run build
cd ..; engine\.venv\Scripts\python -m job_radar        # abre o app
```

- **Testes:** `cd engine; .venv\Scripts\python -m pytest -q; .venv\Scripts\ruff check src tests` e
  `cd ui; npx tsc -b; npm test`. A rede é sempre simulada e os dados de teste são fictícios.
- **Interface no navegador:** `python -m job_radar serve` (porta 8765) + `npm run dev` em `ui/` (porta 5173).
- **Modo demonstração:** `JOBRADAR_DEMO=1` liga fontes fictícias [TESTE], para testar sem rede.
- **Instalador:** `powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SmokeTest -Installer` (precisa do
  Inno Setup 6). Gera `dist\JobRadar-Setup-X.Y.Z.exe`.
- **Nova fonte:** crie `engine/src/job_radar/connectors/<fonte>.py` seguindo o contrato de `connectors/base.py` e
  registre em `connectors/registry.py`. Só integre fontes que permitem acesso automático (Termos de Uso e robots.txt).

Stack: Python (FastAPI, httpx, SQLite com FTS5) + React/TypeScript/Vite numa janela pywebview (WebView2), empacotado
com PyInstaller e Inno Setup. Arquitetura: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · Banco:
[`docs/DATABASE.md`](docs/DATABASE.md) · Notas: [`docs/SCORING.md`](docs/SCORING.md) · Histórico:
[`docs/CHANGELOG.md`](docs/CHANGELOG.md).

## Licença

[MIT](LICENSE): pode usar, copiar e modificar, mantendo o aviso de autoria.
