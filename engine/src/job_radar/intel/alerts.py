"""Avisos de vagas compatíveis nas empresas seguidas (tela Empresas → "Seguir").

Ao fim de cada busca: vagas desta busca com nota ≥ mínimo, abertas, não tratadas e nunca avisadas, cuja empresa
bate com uma empresa seguida (nome normalizado, de qualquer fonte) → um aviso por empresa. Só dados da vaga.
"""

from __future__ import annotations

from collections import defaultdict

from job_radar.db import notify_repo
from job_radar.db.connection import Database
from job_radar.intel.normalize import company_norm
from job_radar.settings.service import ConfigService

AREA = {"backend": "Backend", "software_geral": "Software", "fullstack": "Full stack", "qa": "QA/Testes",
        "rpa_automacao": "RPA/Automação", "frontend": "Frontend", "dados": "Dados", "infra": "Infraestrutura",
        "suporte": "Suporte", "devops_sre": "DevOps/SRE", "outros": "Outra área"}
MAX_LISTED = 3


def _same_company(followed: str, found: str) -> bool:
    """Mesmo nome normalizado, ou um começa com o outro em palavra inteira ("xp" × "xp investimentos")."""
    if not followed or not found:
        return False
    if followed == found:
        return True
    short, long_ = sorted((followed, found), key=len)
    return len(short) >= 2 and long_.startswith(short + " ")


def create_alerts(db: Database, config: ConfigService, run_id: int, include_test: bool = False) -> int:
    followed = [(c.company, company_norm(c.company)) for c in config.list_companies() if c.enabled]
    if not followed:
        return 0
    settings = config.get_settings()
    groups: dict[str, list[dict]] = defaultdict(list)
    for opp in notify_repo.candidates(db, run_id, settings.min_fit_score, include_test):
        found = opp["company_norm"] or company_norm(opp["company"] or "")
        name = next((display for display, key in followed if _same_company(key, found)), None)
        if name:
            groups[name].append(opp)
    for name, opps in groups.items():
        n = len(opps)
        areas = sorted({AREA.get(o["category"] or "", "Outra área") for o in opps})
        title = (f"{name}: {n} vaga{'s' if n > 1 else ''} compatíve{'is' if n > 1 else 'l'} com o seu perfil"
                 f" ({', '.join(areas)})")
        listed = "; ".join(f"{o['title']} (nota {o['fit_score']})" for o in opps[:MAX_LISTED])
        more = f" e mais {n - MAX_LISTED}" if n > MAX_LISTED else ""
        body = f"{listed}{more}. Abra a Busca para conferir e enviar seu currículo."
        notify_repo.add(db, name, title, body, [o["id"] for o in opps])
    return len(groups)
