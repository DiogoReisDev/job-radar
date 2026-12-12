"""Nota de confiabilidade (0–100), separada da compatibilidade.

Mede o quanto dá para confiar que o anúncio é real, atual e leva à candidatura certa.
Tabela em docs/SCORING.md §2. Curtidas, visualizações e comentários nunca contam.
"""

from __future__ import annotations

from datetime import UTC, datetime

from .normalize import parse_date

SOURCE_POINTS = {"ats": 40, "company": 40, "platform": 30, "board": 25, "aggregator": 15, "community": 15, "test": 15}
SOURCE_LABEL = {
    "ats": "sistema de vagas da própria empresa", "company": "site oficial da empresa",
    "platform": "plataforma onde a empresa publica", "board": "site especializado de vagas",
    "aggregator": "agregador de vagas", "community": "comunidade", "test": "fonte de TESTE",
}
STATE_POINTS = {"ativa_confirmada": 35, "provavelmente_ativa": 20, "nao_confirmada": 5}
SOURCE_RANK = {"ats": 0, "company": 0, "platform": 1, "board": 2, "aggregator": 3, "community": 3, "test": 4}


def score(*, best_kind: str, all_kinds: list[str], state: str, posted_at: str | None, has_apply_link: bool,
          company: str, description: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    items: list[tuple[str, int]] = []
    items.append((f"Fonte: {SOURCE_LABEL.get(best_kind, best_kind)}", SOURCE_POINTS.get(best_kind, 15)))
    if state in STATE_POINTS:
        items.append(({"ativa_confirmada": "Atividade confirmada", "provavelmente_ativa": "Provavelmente ativa",
                       "nao_confirmada": "Atividade não confirmada"}[state], STATE_POINTS[state]))
    elif state == "pendente":
        items.append(("Validação ainda não terminou", 0))
    elif state == "nao_verificada":
        items.append(("Atividade não verificada (vaga fora da lista principal)", 0))
    posted = parse_date(posted_at)
    if posted is None:
        items.append(("Sem data de publicação", 0))
    else:
        days = (now - posted).days
        if days <= 15:
            items.append((f"Publicada há {max(days, 0)} dia(s)", 15))
        elif days <= 30:
            items.append((f"Publicada há {days} dias", 8))
        elif days > 60:
            items.append((f"Publicada há {days} dias", -10))
        else:
            items.append((f"Publicada há {days} dias", 0))
    if best_kind not in ("ats", "company") and any(k in ("ats", "company") for k in all_kinds):
        items.append(("Também encontrada em fonte oficial", 10))
    if has_apply_link:
        items.append(("Link de candidatura identificado", 5))
    if not company.strip():
        items.append(("Empresa não identificada", -15))
    elif len(description.strip()) < 200:
        items.append(("Descrição muito curta ou genérica", -15))
    total = max(0, min(100, sum(p for _, p in items)))
    return {"score": total, "items": [{"label": label, "points": p} for label, p in items]}
