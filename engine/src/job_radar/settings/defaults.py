"""Fontes e empresas iniciais. Situação de cada fonte: docs/PLATFORMS.md."""

from __future__ import annotations

DEFAULT_SOURCES: list[dict] = [
    # Prioridade 1
    {"id": "linkedin", "name": "LinkedIn Jobs", "url": "https://www.linkedin.com/jobs/", "tier": 1, "mode": "assisted",
     "note": "Acesso automatizado proibido pelo robots.txt; só links de busca e importação manual."},
    {"id": "gupy", "name": "Gupy", "url": "https://portal.gupy.io/", "tier": 1, "mode": "assisted",
     "note": "Os Termos de Uso proíbem agregar ou copiar partes da plataforma e não há API pública: "
             "só links de busca e importação manual (07/12/2026)."},
    {"id": "indeed", "name": "Indeed Brasil", "url": "https://br.indeed.com/", "tier": 1, "mode": "assisted",
     "note": "Permissão de coleta automatizada não confirmada nos Termos."},
    {"id": "vagas_com", "name": "Vagas.com", "url": "https://www.vagas.com.br/", "tier": 1, "mode": "assisted",
     "note": "robots.txt bloqueia páginas de busca."},
    {"id": "geekhunter", "name": "GeekHunter", "url": "https://www.geekhunter.com/pt/vagas", "tier": 1,
     "mode": "assisted", "note": "Área do candidato exige login; a lista pública de vagas não aceita termo no link."},
    {"id": "programathor", "name": "Programathor", "url": "https://programathor.com.br/", "tier": 1, "mode": "auto",
     "implemented": True,
     "note": "Páginas públicas de vagas (Termos não proíbem acesso automatizado; robots.txt libera /jobs). "
             "Lista inteira + detalhe das vagas não Sênior."},
    # Prioridade 2
    {"id": "trampos", "name": "Trampos", "url": "https://trampos.co/", "tier": 2, "mode": "assisted",
     "note": "Os Termos proíbem expressamente cópias por robô/crawler: só links de busca e importação manual "
             "(07/12/2026)."},
    {"id": "coodesh", "name": "Coodesh", "url": "https://coodesh.com/", "tier": 2, "mode": "assisted",
     "note": "Os Termos proíbem bots, scripts ou meios automatizados sem autorização prévia: só links de busca "
             "e importação manual (07/12/2026)."},
    {"id": "remotar", "name": "Remotar", "url": "https://remotar.com.br/", "tier": 2, "mode": "assisted",
     "note": "Sem API conhecida; a investigar."},
    {"id": "infojobs", "name": "InfoJobs", "url": "https://www.infojobs.com.br/", "tier": 2, "mode": "assisted",
     "note": "Validação mais rigorosa de atualidade."},
    {"id": "catho", "name": "Catho", "url": "https://www.catho.com.br/", "tier": 2, "mode": "assisted",
     "note": "robots.txt bloqueia páginas de busca."},
    {"id": "ciee", "name": "CIEE", "url": "https://portal.ciee.org.br/", "tier": 2, "mode": "auto",
     "implemented": True,
     "note": "Vitrine pública de vagas (a mesma que o portal usa, sem login): estágios da área Informática "
             "(superior e técnico)."},
    {"id": "nube", "name": "Nube", "url": "https://www.nube.com.br/", "tier": 2, "mode": "auto",
     "implemented": True,
     "note": "Painel público de vagas (a política de uso não proíbe acesso automatizado): estágios de áreas de "
             "tecnologia; aprendiz fica de fora."},
    {"id": "cia_estagios", "name": "Cia de Estágios", "url": "https://www.ciadeestagios.com.br/", "tier": 2,
     "mode": "assisted",
     "note": "Os Termos proíbem usar o conteúdo do site em outras plataformas sem conhecimento prévio da empresa: "
             "só link da página de vagas e importação manual (07/12/2026)."},
    # Prioridade 3 — ATS
    {"id": "greenhouse", "name": "Greenhouse (empresas)", "url": "https://boards.greenhouse.io/", "tier": 3,
     "mode": "auto", "implemented": True,
     "note": "API pública oficial de leitura. Busca nas empresas com quadro Greenhouse (tela Empresas)."},
    {"id": "lever", "name": "Lever (empresas)", "url": "https://jobs.lever.co/", "tier": 3, "mode": "auto",
     "implemented": True, "note": "API pública de postagens. Busca nas empresas com quadro Lever (tela Empresas)."},
    {"id": "ashby", "name": "Ashby (empresas)", "url": "https://jobs.ashbyhq.com/", "tier": 3, "mode": "auto",
     "implemented": True, "note": "API pública documentada. Busca nas empresas com quadro Ashby (tela Empresas)."},
    # Prioridade 4
    {"id": "github_vagas", "name": "GitHub (repositórios de vagas)", "url": "https://github.com/backend-br/vagas",
     "tier": 4, "mode": "auto", "implemented": True,
     "note": "API oficial do GitHub: issues abertas dos repositórios de vagas da comunidade (últimos 60 dias). "
             "Sem token: 60 consultas/hora; com GITHUB_TOKEN no .env: 5.000."},
    {"id": "himalayas", "name": "Himalayas (remotas)", "url": "https://himalayas.app/", "tier": 4, "mode": "auto",
     "implemented": True,
     "note": "API pública (os Termos liberam uso pessoal da API, não do site): vagas remotas de entrada abertas a "
             "quem mora no Brasil. 1 consulta por termo do perfil (só a 1ª página: o robots.txt bloqueia a "
             "paginação). Candidatura pelo link do Himalayas."},
    {"id": "buscador", "name": "Buscador (quadros novos de ATS)", "url": "https://brave.com/search/api/", "tier": 4,
     "mode": "auto", "implemented": True,
     "note": "Precisa de SEARCH_API_KEY no .env (Brave Search API, chave própria). Acha quadros Greenhouse/Lever/"
             "Ashby de empresas fora da tela Empresas; as vagas vêm da API oficial do ATS. 3 consultas por busca."},
    {"id": "manual", "name": "Importação manual (site da empresa)", "url": "", "tier": 4, "mode": "manual",
     "implemented": True,
     "note": "Vagas que você colou com link de site próprio de empresa (tela Modo assistido → Importar vaga)."},
]

# Empresas com quadro público verificado por requisição real em 07/12/2026 (número de vagas no dia, todas as
# áreas e países). Aparecem como sugestão na tela Empresas; nada é adicionado sem o usuário pedir.
# Plataformas em modo assistido já atendidas (links de busca + "Importar vaga", Etapa 6 em 07/12/2026).
ASSISTED_READY = {"linkedin", "gupy", "indeed", "vagas_com", "geekhunter", "remotar", "infojobs", "catho",
                  "trampos", "coodesh", "cia_estagios"}
for _s in DEFAULT_SOURCES:
    if _s["id"] in ASSISTED_READY:
        _s["implemented"] = True

SUGGESTED_BOARDS: list[dict] = [
    {"company": "Stone", "ats": "greenhouse", "board": "stone", "jobs": 159},
    {"company": "C6 Bank", "ats": "greenhouse", "board": "c6bank", "jobs": 173},
    {"company": "Banco Inter", "ats": "greenhouse", "board": "inter", "jobs": 81},
    {"company": "QuintoAndar", "ats": "greenhouse", "board": "quintoandar", "jobs": 95},
    {"company": "Gympass (Wellhub)", "ats": "greenhouse", "board": "gympass", "jobs": 73},
    {"company": "EBANX", "ats": "greenhouse", "board": "ebanx", "jobs": 41},
    {"company": "VTEX", "ats": "greenhouse", "board": "vtex", "jobs": 30},
    {"company": "Wildlife Studios", "ats": "greenhouse", "board": "wildlifestudios", "jobs": 13},
    {"company": "Neon", "ats": "lever", "board": "neon", "jobs": 8},
]

DEFAULT_COMPANIES: list[str] = [
    "Bradesco", "Itaú", "Santander", "BTG Pactual", "XP Inc.", "Nubank", "PagBank", "Serasa Experian",
    "Agibank", "Mercado Livre", "IBM", "Accenture", "Deloitte", "PwC", "CI&T", "BRQ Digital Solutions",
]
