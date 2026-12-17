"""Qual currículo enviar para cada vaga (regras locais, sem IA). Regras em docs/SCORING.md.

Compara só os currículos que têm ARQUIVO anexado: são os que o usuário pode mesmo enviar.
Conta: 65% área (foco do currículo × atividade da vaga) + 35% tecnologias pedidas que ele destaca,
e o idioma do anúncio pesa por cima. Empate técnico: fica o principal.
Não muda a nota da vaga, que continua vindo do currículo principal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from job_radar.settings.models import ResumeData

from .classify import CATEGORY_LABEL, classify
from .keywords import canonical, fold
from .normalize import find_techs

if TYPE_CHECKING:
    from job_radar.settings.models import ResumeOut

FOCUS_KEYS = ("software_geral", "backend", "fullstack", "frontend", "mobile", "qa", "rpa_automacao", "dados")
SOFTWARE = frozenset({"software_geral", "backend", "fullstack", "frontend", "mobile"})
W_AREA, W_TECHS = 0.65, 0.35
TIE = 0.04                 # diferença menor que isso = servem praticamente igual
WRONG_LANGUAGE = 0.5
UNKNOWN_FOCUS = 0.4
SPECIALIST = {1: 1.0, 2: 0.95}   # currículo com um foco só vence o que diz servir para tudo
GENERALIST = 0.88


def affinity(job: str, focus: str) -> float:
    """Quanto um currículo com foco `focus` conversa com uma vaga cuja área é `job` (0 a 1)."""
    if job == focus:
        return 1.0
    if job in SOFTWARE and focus in SOFTWARE:
        if "software_geral" in (job, focus):
            return 0.85
        return 0.75 if "fullstack" in (job, focus) else 0.55
    if {job, focus} == {"rpa_automacao", "dados"}:
        return 0.5
    if job in FOCUS_KEYS and focus in FOCUS_KEYS:
        return 0.35
    return 0.3             # infraestrutura, suporte ou "outra área": nenhum foco encaixa melhor que o outro


def infer_focus(name: str, data: ResumeData) -> list[str]:
    """Áreas que o currículo destaca, quando o usuário não marcou nenhuma: o nome da versão diz ("QA", "Dados")
    ou, sem isso, o texto."""
    if named := title_focus(name):
        return named
    work = "\n".join([data.summary, *(f"{e.role}\n{e.description}" for e in data.experiences),
                      *(f"{p.name}\n{p.description}" for p in data.projects)])
    dist = classify(name, work, "\n".join(data.skills), "", "", True).distribution
    areas = [(k, v) for k, v in dist.items() if k in FOCUS_KEYS]
    if not areas:
        return []
    best = areas[0][1]
    return [k for k, v in areas if v >= max(0.2, best * 0.6)][:2]


def title_focus(title: str) -> list[str]:
    """Áreas escritas no título do currículo (ou no nome do arquivo); vazio se ele não diz nenhuma."""
    dist = {k: v for k, v in classify(title, "", "", "", "", True).distribution.items() if k in FOCUS_KEYS}
    best = max(dist.values(), default=0.0)
    areas = [k for k, v in dist.items() if v > best * 0.5]
    if "dados" not in areas and re.search(r"(?<![a-z])(dados|data)(?![a-z])", fold(title)):
        areas.append("dados")
    return areas[:3]


@dataclass
class Candidate:
    """Currículo já preparado para comparar."""

    id: int
    name: str
    file_name: str
    file_path: str
    is_primary: bool
    language: str
    focus: list[str]
    shown: set[str] = field(default_factory=set)    # tecnologias usadas em experiência ou projeto
    listed: set[str] = field(default_factory=set)   # tecnologias só listadas


def candidates(resumes: list[ResumeOut]) -> list[Candidate]:
    out = []
    for r in resumes:
        if r.file is None or r.file.missing:
            continue
        d = r.data
        work = "\n".join([d.summary, *(f"{e.role}\n{e.description}" for e in d.experiences),
                          *(f"{p.name}\n{p.description}" for p in d.projects)])
        used = [*find_techs(work), *(t for e in d.experiences for t in e.technologies),
                *(t for p in d.projects for t in p.technologies)]
        out.append(Candidate(
            id=r.id, name=r.name, file_name=r.file.name, file_path=r.file.path, is_primary=r.is_primary,
            language=d.doc_language, focus=list(d.focus or r.inferred_focus),
            shown={fold(canonical(t)) for t in used}, listed={fold(canonical(t.name)) for t in d.technologies}))
    return out


def _area(c: Candidate, category: dict) -> float:
    if not c.focus:
        return UNKNOWN_FOCUS
    main = max(affinity(category["main"], f) for f in c.focus)
    dist = category.get("distribution") or {category["main"]: 1.0}
    total = sum(dist.values()) or 1.0
    spread = sum(share * max(affinity(k, f) for f in c.focus) for k, share in dist.items()) / total
    return (0.7 * main + 0.3 * spread) * SPECIALIST.get(len(c.focus), GENERALIST)


def _techs(c: Candidate, required: list[str], extra: list[str]) -> float:
    total = got = 0.0
    for names, weight in ((required, 1.0), (extra, 0.4)):
        for t in names:
            key = fold(canonical(t))
            total += weight
            got += weight * (1.0 if key in c.shown else 0.6 if key in c.listed else 0.0)
    return got / total if total else 0.5


def _reasons(c: Candidate, category: dict, required: list[str], extra: list[str], english: bool) -> list[str]:
    main = category["main"]
    label = CATEGORY_LABEL.get(main, main)
    out = []
    if main in c.focus:
        out.append(f"Foco em {label}, igual à vaga.")
    elif c.focus and main in FOCUS_KEYS:
        near = max(c.focus, key=lambda f: affinity(main, f))
        if affinity(main, near) >= 0.5:
            out.append(f"Foco em {CATEGORY_LABEL[near]}, área próxima da vaga ({label}).")
    shown = [t for t in dict.fromkeys([*required, *extra]) if fold(canonical(t)) in c.shown][:3]
    if shown:
        out.append(f"Mostra uso de {', '.join(shown)}, que a vaga cita.")
    if english and c.language == "en":
        out.append("Está em inglês, como o anúncio.")
    elif english:
        out.append("O anúncio está em inglês, e você não anexou um currículo em inglês para esta área.")
    return out


def pick(facts: dict, category: dict, cands: list[Candidate]) -> dict | None:
    """`facts` = fatos da vaga (required_techs, differential_techs, english); `category` = fit_details["category"]."""
    if not cands:
        return None
    required, extra = facts.get("required_techs") or [], facts.get("differential_techs") or []
    english = bool(facts.get("english"))
    wanted = "en" if english else "pt"
    scored = []
    for c in cands:
        value = W_AREA * _area(c, category) + W_TECHS * _techs(c, required, extra)
        scored.append((value if c.language == wanted else value * WRONG_LANGUAGE, c))
    top = max(v for v, _ in scored)
    close = [(v, c) for v, c in scored if top - v <= TIE]
    best = next((c for _, c in close if c.is_primary), max(close, key=lambda vc: vc[0])[1])
    others = sorted((vc for vc in scored if vc[1] is not best), key=lambda vc: -vc[0])
    reasons = _reasons(best, category, required, extra, english)
    tie = len(close) > 1
    if tie:
        names = ", ".join(c.name for _, c in close if c is not best)
        reasons.append(f"Serve quase igual: {names}.")
    if not reasons:
        reasons.append("É o único currículo com arquivo." if len(cands) == 1
                       else "Nenhum dos seus currículos tem foco nesta área; este é o que chega mais perto.")
    return {"resume_id": best.id, "name": best.name, "file_name": best.file_name, "file_path": best.file_path,
            "reasons": reasons, "tie": tie, "others": [{"resume_id": c.id, "name": c.name} for _, c in others]}
