"""Ordenação, limite por plataforma e fila secundária (docs/SCORING.md §3).

Calculado na hora da consulta, a partir das notas gravadas: muda na hora quando o usuário
altera o limite, o mínimo ou os pesos.
"""

from __future__ import annotations

from .liveness import DEAD_STATES
from .normalize import parse_date


def rank_key(o: dict, weight_fit: float) -> tuple:
    fit = o.get("fit_score") or 0
    rel = o.get("reliability_score") or 0
    return (-(fit * weight_fit + rel * (1 - weight_fit)), -_ts(o.get("posted_at") or o.get("first_found_at")))


def _ts(value: str | None) -> float:
    d = parse_date(value)
    return d.timestamp() if d else 0.0


def rank(opps: list[dict], *, per_platform: int, min_fit: int, weight_fit: float) -> dict[str, list[dict]]:
    """Divide em principais (até N por plataforma), fila secundária e descartadas, cada uma com motivo."""
    main: list[dict] = []
    secondary: list[dict] = []
    discarded: list[dict] = []
    per_source: dict[str, int] = {}
    for o in sorted(opps, key=lambda o: rank_key(o, weight_fit)):
        if o["activity_state"] in DEAD_STATES:
            discarded.append({**o, "reason": "Vaga expirada." if o["activity_state"] == "expirada" else "Link inválido."})
            continue
        if o.get("fit_blocked"):
            blocks = o.get("fit_details", {}).get("blocks") or ["Bloqueada pelas regras do perfil."]
            secondary.append({**o, "reason": " ".join(blocks)})
            continue
        if (o.get("fit_score") or 0) < min_fit:
            secondary.append({**o, "reason": f"Compatibilidade abaixo do mínimo ({min_fit})."})
            continue
        src = o["best_source_id"]
        if per_source.get(src, 0) >= per_platform:
            secondary.append({**o, "reason": f"Além do limite de {per_platform} vagas desta plataforma."})
            continue
        per_source[src] = per_source.get(src, 0) + 1
        main.append({**o, "reason": None})
    return {"main": main, "secondary": secondary, "discarded": discarded}
