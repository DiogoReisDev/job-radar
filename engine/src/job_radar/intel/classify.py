"""Classificador de atividade principal: o que a pessoa vai FAZER na vaga.

Lê o título (peso alto) e as responsabilidades (peso médio). Requisitos e diferenciais contam
pouco: citar Docker ou Linux como conhecimento não transforma a vaga em infraestrutura.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .keywords import fold

CATEGORY_TERMS: dict[str, list[str]] = {
    "backend": ["backend", "back-end", "back end", "apis", "api rest", "microsservicos", "microservices",
                "regras de negocio", "django", "flask", "fastapi", "spring", "node.js", "nestjs", ".net",
                "servicos web", "integracoes", "desenvolvimento de banco de dados",
                "desenvolvimento de bancos de dados"],
    "fullstack": ["full stack", "fullstack", "full-stack"],
    "frontend": ["front-end", "frontend", "front end", "interfaces", "ui/ux", "react", "angular", "vue",
                 "html", "css", "figma", "layouts", "design system", "web design"],
    "qa": ["qa", "quality assurance", "testes", "teste de software", "casos de teste", "automacao de testes",
           "selenium", "cypress", "playwright", "analista de testes", "tester", "homologacao", "bugs",
           "qualidade de software", "test automation"],
    "rpa_automacao": ["rpa", "uipath", "automation anywhere", "blue prism", "power automate", "robos",
                      "automacao de processos", "bots", "automacoes", "automacao"],
    "software_geral": ["desenvolvedor", "desenvolvimento de software", "programador", "engenharia de software",
                       "software engineer", "developer", "desenvolvimento de sistemas", "software",
                       "desenvolvimento de aplicacoes", "desenvolver aplicacoes"],
    "dados": ["analista de dados", "engenheiro de dados", "cientista de dados", "data analyst", "data engineer",
              "data science", "power bi", "etl", "machine learning", "business intelligence", "dashboards",
              "ai engineer", "ml engineer", "modelo de dados", "modelagem de dados", "engenheiro de ia",
              "engenheira de ia", "engenheiro de machine learning", "analise de dados", "engenharia de dados",
              "ciencia de dados", "estagio em dados", "estagio dados", "estagiario de dados", "area de dados"],
    "mobile": ["mobile", "android", "ios", "flutter", "react native", "aplicativos moveis"],
    "infra": ["infraestrutura", "servidores", "redes", "network", "windows server", "active directory",
              "cabeamento", "datacenter", "vmware", "firewall", "sysadmin", "administracao de sistemas",
              "administracao de servidores", "telefonia", "backup", "sistemas operacionais",
              "links de internet", "links internet", "conectividade",
              "equipamentos de rede"],
    "suporte": ["suporte", "help desk", "helpdesk", "service desk", "atendimento ao usuario", "chamados", "n1", "n2",
                "suporte tecnico", "field service", "instalacao de equipamentos", "manutencao de computadores",
                "atendimento a usuarios", "hardware", "instalacao", "configuracao de softwares",
                "diagnosticos de problemas", "diagnostico de problemas", "equipamentos de informatica",
                "manutencao de software e hardware", "montagem de equipamentos"],
    "devops_sre": ["devops", "sre", "site reliability", "observabilidade", "kubernetes", "terraform",
                   "pipelines de deploy", "cloud engineer", "engenheiro de plataforma", "monitoramento de ambientes"],
}
INFRA_LIKE = ("infra", "suporte", "devops_sre")
CATEGORY_LABEL = {
    "backend": "Backend", "fullstack": "Full stack", "frontend": "Frontend", "qa": "QA e testes",
    "rpa_automacao": "RPA e automação", "software_geral": "Desenvolvimento de software", "dados": "Dados",
    "mobile": "Mobile", "infra": "Infraestrutura", "suporte": "Suporte", "devops_sre": "DevOps / SRE",
    "outros": "Outra área",
}
_PATTERNS = {cat: [re.compile(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])") for t in terms]
             for cat, terms in CATEGORY_TERMS.items()}

# Títulos de outras áreas (calibrado com vagas reais em 07/12/2026: "Client Services", "Liderança Comercial",
# "Supervisor de Atendimento", "Analista de Marketing | CRM"…). Prefixos: "advogad" pega advogado/advogada.
NON_TECH_TITLE = [
    "comercial", "vendas", "vendedor", "sales", "marketing", "atendimento", "customer service", "client services",
    "customer success", "customer excellence", "relacionamento", "recrutador", "recrutamento", "recruiter",
    "recruiting", "talent acquisition", "recursos humanos", "people partner", "departamento pessoal", "financeiro",
    "financial planning", "fp&a", "controladoria", "controllership", "contabil", "contador", "fiscal", "tributari",
    "juridico", "advogad", "legal counsel", "compliance", "auditoria", "audit", "procurement", "compras",
    "investimentos", "assessor", "consultor de servicos financeiros", "private bank", "banker", "crm", "growth",
    "conteudo", "content", "comunicacao", "social media", "trader", "credito", "cobranca", "ouvidoria", "sdr", "bdr",
    "account executive", "account manager", "revenue", "tesouraria", "treasury", "risco de credito", "underwriting",
    "seguros", "logistica", "supply chain", "facilities",
]
_NON_TECH = [re.compile(r"(?<![a-z0-9])" + re.escape(t)) for t in NON_TECH_TITLE]
MIN_TECH_TERMS_WITHOUT_TITLE = 2


@dataclass
class Activity:
    main: str
    distribution: dict[str, float]  # parcela de cada categoria (soma 1)
    infra_share: float              # parcela de infra/suporte/DevOps no TRABALHO (título + responsabilidades)


def _score(text: str, weight: float, acc: dict[str, float]) -> None:
    t = fold(text)
    if not t:
        return
    for cat, pats in _PATTERNS.items():
        hits = sum(1 for p in pats if p.search(t))
        if hits:
            acc[cat] = acc.get(cat, 0.0) + weight * min(hits, 4)


def _distinct_terms(text: str) -> int:
    t = fold(text)
    return sum(1 for pats in _PATTERNS.values() for p in pats if p.search(t)) if t else 0


OTHER = Activity("outros", {"outros": 1.0}, 0.0)


def classify(title: str, responsibilities: str, requirements: str, differentials: str, other: str,
             structured: bool) -> Activity:
    """Sem termo técnico no título, a vaga só é de tecnologia se o trabalho descrito tiver evidência clara
    (≥ 2 termos técnicos diferentes); título de outra área (comercial, marketing, RH…) é "Outra área"."""
    title_tech = _distinct_terms(title) > 0
    if not title_tech:
        if any(p.search(fold(title)) for p in _NON_TECH):
            return OTHER
        work_text = responsibilities if structured else f"{responsibilities}\n{other}"
        if _distinct_terms(work_text) < MIN_TECH_TERMS_WITHOUT_TITLE:
            return OTHER
    work: dict[str, float] = {}
    _score(title, 4.0, work)
    _score(responsibilities, 2.0, work)
    if not structured:
        _score(other, 1.5, work)
    total_work = sum(work.values())
    infra_share = sum(work.get(c, 0.0) for c in INFRA_LIKE) / total_work if total_work else 0.0

    acc = dict(work)
    _score(requirements, 0.3, acc)
    _score(differentials, 0.1, acc)
    if structured:
        _score(other, 0.5, acc)
    total = sum(acc.values())
    if not total:
        return Activity("outros", {"outros": 1.0}, 0.0)
    dist = {k: round(v / total, 3) for k, v in sorted(acc.items(), key=lambda kv: -kv[1])}
    main = next(iter(dist))
    # "Desenvolvedor" é genérico: se houver uma área específica forte, ela é a principal.
    if main == "software_geral":
        specific = [(k, v) for k, v in dist.items() if k != "software_geral" and k not in INFRA_LIKE]
        if specific and specific[0][1] >= dist["software_geral"] * 0.6:
            main = specific[0][0]
    if infra_share > 0.5:
        main = max(INFRA_LIKE, key=lambda c: work.get(c, 0.0))
    return Activity(main, dist, round(infra_share, 3))
