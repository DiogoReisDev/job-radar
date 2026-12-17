# Instalação — Job Radar

Guia para instalar, atualizar e remover o Job Radar no Windows. Para desenvolver (rodar pelo código), veja `CLAUDE.md` §17.

## Requisitos
- Windows 10 ou 11, 64 bits.
- **Microsoft Edge WebView2 Runtime** (desenha a janela do app). Já vem no Windows 10/11 atualizado. Se faltar, o instalador avisa e oferece abrir a página oficial da Microsoft: https://developer.microsoft.com/microsoft-edge/webview2/ (baixar o "Evergreen Bootstrapper").
- Internet só para buscar vagas. Sem internet o app abre e mostra o que já foi salvo.
- **Não precisa** de Python, Node, nem de permissão de administrador.

## Instalar
1. Rode `JobRadar-Setup-X.Y.Z.exe` (fica em `dist\` depois do build).
2. O Windows pode mostrar "O Windows protegeu o computador" (SmartScreen), porque o instalador não tem assinatura digital paga. Clique em **Mais informações → Executar assim mesmo** — só faça isso com o instalador que você mesmo gerou.
3. Escolha se quer atalho na área de trabalho e conclua. O app abre no fim (opcional).

O programa vai para `%LOCALAPPDATA%\Programs\Job Radar` (só para o seu usuário).

## Onde ficam os seus dados
`%LOCALAPPDATA%\JobRadar\` — separado do programa:

| Pasta/arquivo | O que é |
|---|---|
| `jobradar.db` | Banco (perfil e currículos cifrados com DPAPI, vagas, histórico, candidaturas) |
| `curriculos\` | PDF/Word de cada currículo, prontos para anexar nas candidaturas (sem cifra) |
| `backups\` | Cópia automática antes de cada migração do banco |
| `logs\` | Registros do app (sem dados do currículo) |
| `cache\` | Cache temporário (pode ser apagado) |
| `.env` | Chaves opcionais (você cria; veja abaixo) |

Os dados cifrados só abrem no **mesmo usuário do Windows**. Em outro computador ou usuário, é preciso recadastrar o perfil.

## Chaves opcionais (`.env`)
O app funciona sem nenhuma chave. Para ligar os extras, crie `%LOCALAPPDATA%\JobRadar\.env` (modelo: `.env.example` do repositório) com:

```
# Buscador de quadros novos de ATS (Brave Search API)
SEARCH_API_PROVIDER=brave
SEARCH_API_KEY=sua-chave

# Mais cota na API do GitHub (opcional)
GITHUB_TOKEN=seu-token
```

Feche e abra o app depois de mudar o `.env`. Nunca compartilhe esse arquivo.

## Atualizar
Rode o instalador da versão nova por cima (com o app fechado; o instalador pede para fechar se estiver aberto). Os dados ficam. Se a versão nova mudar o banco, o app faz backup em `backups\` antes de migrar.

## Recursos que dependem do app aberto
- **Busca automática e sininho:** com o app aberto, ele refaz a busca a cada N horas (Preferências, padrão 12; 0 desliga) e avisa no 🔔 quando aparece vaga compatível numa empresa que você segue (tela Empresas → Seguir). Com o app fechado nada roda; os avisos aparecem na próxima busca.
- **Importar currículo:** tela Currículos → "Importar de arquivo" (PDF, .docx, .odt, .txt). Confira a versão criada e clique em "Tornar principal".

## Modo captura
Barra lateral → **⧉ Modo captura** (ou Outras plataformas → Abrir modo captura). Abre uma janela pequena por cima das outras. Em cada vaga que você estiver vendo no navegador: **Ctrl+A, Ctrl+C** (texto) e, para salvar com link, **Ctrl+L, Ctrl+C** (endereço). A nota aparece na hora; **Salvar** manda para Candidaturas → Novas e **Ignorar** descarta. Fechar a janelinha desliga a leitura.

## Desinstalar
**Configurações → Aplicativos → Job Radar → Desinstalar** (ou o atalho "Desinstalar o Job Radar" no menu Iniciar).
A desinstalação **não apaga os seus dados**; ela avisa onde eles ficaram. Para apagar tudo, exclua `%LOCALAPPDATA%\JobRadar` à mão depois.

## Problemas comuns
| Sintoma | O que fazer |
|---|---|
| App não abre / janela branca | Instale o WebView2 Runtime (link acima) e abra de novo |
| Fonte "Buscador" não aparece | Falta `SEARCH_API_KEY` no `.env` |
| GitHub "cota acabou" | Espere o horário mostrado ou ponha `GITHUB_TOKEN` no `.env` |
| Outro erro | Veja o arquivo mais recente em `%LOCALAPPDATA%\JobRadar\logs\` |

## Gerar o instalador (desenvolvimento)
Na raiz do repositório, com o ambiente de desenvolvimento pronto (`CLAUDE.md` §17) e o **Inno Setup 6** instalado:

```
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SmokeTest -Installer
```

Gera `dist\JobRadar\` (programa) e `dist\JobRadar-Setup-X.Y.Z.exe`. A versão vem de `engine\src\job_radar\__init__.py`. O ícone é gerado por `packaging\make_icon.py` (só biblioteca padrão; o `.ico` já está versionado).
