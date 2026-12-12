"""Termos de busca a partir do perfil: cargos + palavras-chave extras.

Cada palavra-chave extra vira consultas combinadas com as senioridades escolhidas
("Estágio JavaScript", "JavaScript Júnior"). Sinônimos são unificados (JS = JavaScript).
"""

from __future__ import annotations

from job_radar.intel.keywords import dedupe, fold
from job_radar.settings.models import Profile


def keyword_queries(profile: Profile) -> list[str]:
    out: list[str] = []
    for kw in dedupe(profile.positive_keywords):
        combos = []
        if "estagio" in profile.seniorities:
            combos.append(f"Estágio {kw}")
        if "junior" in profile.seniorities:
            combos.append(f"{kw} Júnior")
        out.extend(combos or [kw])  # sem senioridade escolhida: o termo puro
    return out


def search_terms(profile: Profile) -> list[str]:
    """Lista final, sem repetições (comparação sem acento/maiúsculas)."""
    seen: set[str] = set()
    out: list[str] = []
    for t in [*profile.search_terms, *keyword_queries(profile)]:
        if t.strip() and fold(t) not in seen:
            seen.add(fold(t))
            out.append(t.strip())
    return out
