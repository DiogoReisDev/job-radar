# Job Radar

App desktop para Windows que **busca vagas de estágio, trainee e júnior em várias fontes**, descarta as encerradas,
duplicadas e incompatíveis, dá uma **nota de compatibilidade com o seu perfil e currículo** e organiza as suas
candidaturas. Tudo roda no seu computador, sem custo e sem inteligência artificial paga: as notas vêm de regras
locais e explicadas.

> O Job Radar **nunca se candidata por você** e **não acessa plataformas que proíbem robôs**. Para essas, ele monta
> os links de busca e você importa a vaga que quiser.

## O que ele faz

- **Busca em várias fontes ao mesmo tempo**, com progresso por fonte, e pausa, continua ou interrompe a qualquer
  momento (o progresso sobrevive ao fechamento do app).
- **Junta a mesma vaga** que aparece em mais de um lugar e reconhece vagas que você já viu ou descartou.
- **Confere se a vaga ainda está aberta** (5 estados, com cache).
- **Duas notas separadas, de 0 a 100, com os motivos**: compatibilidade com você (área, tecnologias que você
  declarou, senioridade, local, formação, idioma, contrato) e confiabilidade do anúncio.
- **Lista principal com no máximo 10 vagas por plataforma**; o resto vai para uma fila secundária, sem sumir.
- **Candidaturas**: status (enviar, enviada, sem interesse, arquivada) com data e hora, link de acompanhamento,
  observações, contadores, filtros e busca por texto.
- **Currículos**: várias versões, com importação de PDF, Word (.docx), OpenDocument (.odt) ou texto, lida no próprio
  computador. O app nunca presume uma tecnologia que você não cadastrou.
- **Empresas que você segue**: busca direto no site de vagas oficial delas (Greenhouse, Lever, Ashby) e avisa num
  sininho quando aparece vaga compatível. Busca automática a cada N horas com o app aberto.

## Fontes

| Modo | Fontes | Como funciona |
|---|---|---|
| **Automático** | Greenhouse, Lever e Ashby (sites de vagas das empresas), GitHub (repositórios de vagas), Programathor, Nube, CIEE, Himalayas, buscador oficial (opcional, com chave própria) | O app lê as vagas por APIs públicas ou páginas que permitem acesso automático |
| **Assistido** | LinkedIn, Gupy, Indeed, Vagas.com, Catho, InfoJobs, GeekHunter, Remotar, Trampos, Coodesh, Cia de Estágios | Os Termos de Uso proíbem robôs (ou o site bloqueia). O app **não acessa**: monta os links de busca com os seus termos e você cola a vaga em **Importar vaga** |
| **Manual** | Qualquer outro site | Você cola o link e o texto da vaga |

Detalhes, evidências e datas dos testes de cada fonte: [`docs/PLATFORMS.md`](docs/PLATFORMS.md).

## Privacidade

- Perfil, currículos, observações e links de acompanhamento ficam **só no seu computador**, cifrados com a proteção
  de dados do Windows (DPAPI) e ligados ao seu usuário.
- Nenhum dado pessoal é enviado a serviços externos. Os logs filtram nome, e-mail, telefone e links do perfil.
- Chaves de API são **opcionais** e ficam num arquivo `.env` local (modelo em [`.env.example`](.env.example)); nunca
  são versionadas.
- O app não guarda senhas de plataformas.

## Instalar (Windows 10/11)

1. Baixe o instalador `JobRadar-Setup-X.Y.Z.exe` (ou gere a partir do código, abaixo).
2. Execute. Ele instala só para o seu usuário, sem pedir administrador. Precisa do Microsoft Edge WebView2, que já
   vem no Windows atualizado (o instalador avisa se faltar).
3. O instalador não tem assinatura digital: se o Windows avisar, clique em **Mais informações → Executar assim mesmo**.

Guia completo (dados, atualizar, desinstalar, problemas comuns): [`docs/INSTALL.md`](docs/INSTALL.md).

## Primeiros passos

1. **Perfil**: o app começa em branco. Preencha onde quer trabalhar, contrato e senioridade, áreas e cargos
   pesquisados (há sugestões prontas). A tela mostra o que falta.
2. **Currículos**: importe o seu currículo e confira o nível de cada tecnologia.
3. **Empresas**: siga as empresas que te interessam e clique em **Descobrir** para achar o site de vagas delas.
4. **Busca**: clique em **Iniciar busca**. Depois, passe em **Outras plataformas** para as assistidas.

## Desenvolvimento

Requisitos: Windows, Python 3.13, Node.js (LTS).

```powershell
cd engine; python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
cd ..\ui; npm install; npm run build
cd ..; engine\.venv\Scripts\python -m job_radar        # abre o app
```

- **Testes:** `cd engine; .venv\Scripts\python -m pytest -q; .venv\Scripts\ruff check src tests` e
  `cd ui; npx tsc -b; npm test`. A rede é sempre simulada e os dados de teste são fictícios.
- **Interface no navegador:** `python -m job_radar serve` (porta 8765) + `npm run dev` em `ui/`.
- **Modo demonstração:** `JOBRADAR_DEMO=1` liga fontes fictícias marcadas [TESTE], para testar sem rede.
- **Instalador:** `powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SmokeTest -Installer` (precisa do
  Inno Setup 6).

Stack: Python (FastAPI, httpx, SQLite com FTS5) + React/TypeScript/Vite numa janela pywebview (WebView2),
empacotado com PyInstaller e Inno Setup. Arquitetura: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · Banco:
[`docs/DATABASE.md`](docs/DATABASE.md) · Notas: [`docs/SCORING.md`](docs/SCORING.md) · Histórico:
[`docs/CHANGELOG.md`](docs/CHANGELOG.md).

## Licença

[MIT](LICENSE): pode usar, copiar e modificar, mantendo o aviso de autoria.
