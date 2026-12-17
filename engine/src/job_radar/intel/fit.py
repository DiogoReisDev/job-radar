"""Nota de compatibilidade (0–100), com motivos.

Ordem: bloqueios → atividade principal → 8 componentes ponderados (25/20/15/15/8/7/5/5)
→ palavras-chave (±5) → faixa. Regras em docs/SCORING.md.

Regra de ouro: só conta como conhecimento o que está no currículo, com o nível declarado.
Palavras-chave extras ajudam a achar e somam um pouco, mas não viram competência.
Os motivos não citam dados pessoais (nome, contato, instituição) — ficam no banco sem cifra.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

from job_radar.settings.models import AppSettings, Profile, ResumeData

from .classify import CATEGORY_LABEL, INFRA_LIKE, classify
from .keywords import canonical, contains, fold

# Mude ao alterar as regras de nota/classificação: as notas já gravadas são recalculadas na próxima leitura.
RULES_VERSION = 6  # 5: seção do perfil vazia = sem preferência; 6: "Estágio em Dados" é reconhecido como Dados

WEIGHTS = {"area": 25, "techs": 20, "seniority": 15, "place": 15, "differentials": 8, "education": 7,
           "language": 5, "contract": 5}
LEVEL_WEIGHT = {"basico": 0.85, "intermediario": 1.0, "avancado": 1.0}
LEVEL_LABEL = {"basico": "básico", "intermediario": "intermediário", "avancado": "avançado"}
LANG_ORDER = {"basico": 1, "tecnico": 1, "intermediario": 2, "avancado": 3, "fluente": 4, "nativo": 5}
SENIORITY_LABEL = {"estagio": "Estágio", "trainee": "Trainee", "junior": "Júnior", "pleno": "Pleno",
                   "senior_plus": "Sênior/Especialista/Liderança", None: "não informado"}
CONTRACT_LABEL = {"estagio": "estágio", "clt": "CLT", "pj": "PJ", "trainee": "trainee", "temporario": "temporário"}
MODALITY_LABEL = {"presencial": "Presencial", "hibrido": "Híbrida", "remoto": "Remota"}
INFRA_PENALTY = 15
# Categoria do classificador -> o que o usuário marca em "Evitar quando for o trabalho principal".
AVOID_MAP = {"infra": {"infraestrutura", "redes", "servidores", "ambientes_corporativos"}, "suporte": {"suporte"},
             "devops_sre": {"devops_sre"}}


@dataclass
class FitContext:
    """Perfil + currículo principal já preparados para comparar."""

    profile: Profile
    settings: AppSettings
    techs: dict[str, tuple[str, str]] = field(default_factory=dict)  # fold(canônico) -> (nome, nível)
    languages: dict[str, int] = field(default_factory=dict)          # "ingles" -> nível numérico
    education: list[str] = field(default_factory=list)               # status de cada formação
    experience_months: int = 0
    has_resume: bool = False

    @classmethod
    def build(cls, profile: Profile, resume: ResumeData | None, settings: AppSettings,
              now: datetime | None = None) -> FitContext:
        ctx = cls(profile=profile, settings=settings, has_resume=resume is not None)
        if resume is None:
            return ctx
        for t in resume.technologies:
            ctx.techs[fold(canonical(t.name))] = (t.name, t.level)
        for lang in resume.languages:
            name = fold(lang.name)
            key = "ingles" if name in ("ingles", "english") else "espanhol" if name in ("espanhol", "spanish") else name
            ctx.languages[key] = LANG_ORDER.get(lang.level, 1)
        ctx.education = [e.status for e in resume.education]
        now = now or datetime.now(UTC)
        for exp in resume.experiences:
            start = _ym(exp.start)
            end = _ym(exp.end) or (now.year, now.month)
            if start:
                ctx.experience_months += max(0, (end[0] - start[0]) * 12 + end[1] - start[1] + 1)
        return ctx

    def tech_level(self, name: str) -> tuple[str, str] | None:
        return self.techs.get(fold(canonical(name)))


def _ym(value: str) -> tuple[int, int] | None:
    m = re.match(r"^(\d{4})(?:-(\d{1,2}))?", value or "")
    return (int(m.group(1)), int(m.group(2) or 1)) if m else None


@dataclass
class Component:
    key: str
    label: str
    weight: int
    fraction: float
    notes: list[str] = field(default_factory=list)

    @property
    def points(self) -> float:
        return round(self.weight * max(0.0, min(1.0, self.fraction)), 1)


def _band(score: int, settings: AppSettings) -> str:
    b = settings.fit_bands
    if score >= b.excellent:
        return "excelente"
    if score >= b.good:
        return "boa"
    if score >= b.intermediate:
        return "intermediaria"
    return "baixa"


def _in_locations(city: str | None, profile: Profile) -> bool:
    return bool(city) and fold(city) in {fold(loc.city) for loc in profile.locations}


# ---------------------------------------------------------------- bloqueios

def blocks(f: dict, ctx: FitContext) -> list[str]:
    p = ctx.profile
    out: list[str] = []
    mod, city = f.get("modality"), f.get("city")
    if f.get("remote_abroad"):
        out.append("Exige morar fora do Brasil.")
    picks_cities = bool(p.locations) and not p.allow_region_expansion
    if mod in ("presencial", "hibrido") and city and picks_cities and not _in_locations(city, p):
        out.append(f"{MODALITY_LABEL[mod]} em {city}, fora das cidades escolhidas.")
    if mod is None and city and picks_cities and not _in_locations(city, p):
        out.append(f"Em {city} (modalidade não informada), fora das cidades escolhidas.")
    if mod == "remoto" and not p.accept_remote_brazil:
        out.append("Vaga remota, e você desligou vagas remotas.")
    sen, years = f.get("seniority"), f.get("years_required")
    # Sênior/liderança bloqueia sempre ("2 anos em gestão de pessoas" não torna a vaga júnior); Pleno só
    # quando a experiência pedida passa do limite ou não é informada.
    if sen == "senior_plus" or (sen == "pleno" and (years is None or years > p.max_years_required)):
        out.append(f"Nível {SENIORITY_LABEL[sen]}: acima do que você busca.")
    contract = f.get("contract")
    if contract in ("pj", "temporario") and p.contract_types and contract not in p.contract_types:
        out.append(f"Contrato {CONTRACT_LABEL[contract]}, que você não marcou.")
    for kw in p.negative_keywords:
        if contains(f.get("title", ""), kw):
            out.append(f'O título tem a palavra-chave negativa "{kw}".')
    return out


# ---------------------------------------------------------------- componentes

def _area(f: dict, ctx: FitContext, act) -> Component:
    p = ctx.profile
    prio = set(p.priority_categories)
    c = Component("area", "Área e atividade", WEIGHTS["area"], 0.0)
    label = CATEGORY_LABEL.get(act.main, act.main)
    mapping = {"backend": "backend", "software_geral": "software", "fullstack": "fullstack", "qa": "qa",
               "rpa_automacao": "rpa_automacao"}
    main = act.main
    if not prio and main not in INFRA_LIKE and main != "outros":
        c.fraction = 0.7
        c.notes.append(f"Atividade principal: {label}. Escolha suas áreas prioritárias no Perfil para a nota "
                       "ficar mais precisa.")
        return c
    if main in mapping and mapping[main] in prio:
        c.fraction = 1.0
        c.notes.append(f"Atividade principal: {label} (área prioritária).")
    elif main == "frontend":
        if "frontend_estagio" in prio and f.get("seniority") == "estagio":
            c.fraction = 1.0
            c.notes.append("Frontend em estágio (área prioritária).")
        else:
            c.fraction = 0.4
            c.notes.append("Frontend fora de estágio: você só prioriza frontend em estágio.")
    elif main in INFRA_LIKE:
        avoided = bool(AVOID_MAP[main] & set(p.avoid_categories))
        c.fraction = 0.0 if avoided else 0.3
        c.notes.append(f"O trabalho principal é {label.lower()}" + (", que você prefere evitar." if avoided else "."))
    elif main in ("dados", "mobile"):
        c.fraction = 0.4
        c.notes.append(f"Atividade principal: {label}, fora das áreas prioritárias.")
    elif main == "outros":
        c.fraction = 0.0
        c.notes.append("Não parece uma vaga de tecnologia nas áreas que você busca.")
    else:
        c.fraction = 0.6
        c.notes.append(f"Atividade principal: {label}.")
    # Bônus pelas áreas transversais do perfil.
    title_resp = f"{f.get('title', '')}\n{f.get('responsibilities', '')}"
    if "python" in prio and main not in INFRA_LIKE and (contains(f.get("title", ""), "Python")
                                                         or "Python" in f.get("required_techs", [])):
        c.fraction = min(1.0, c.fraction + 0.15)
        c.notes.append("Python como tecnologia central.")
    if "apis_integracoes" in prio and main not in INFRA_LIKE and re.search(r"\b(apis?|integraco?e?s?)\b", fold(title_resp)):
        c.fraction = min(1.0, c.fraction + 0.1)
    return c


def _techs(f: dict, ctx: FitContext) -> tuple[Component, list[str], list[str]]:
    c = Component("techs", "Tecnologias obrigatórias", WEIGHTS["techs"], 0.6)
    required = f.get("required_techs", [])
    met, missing = [], []
    if not required:
        c.notes.append("A vaga não lista tecnologias obrigatórias reconhecíveis.")
        return c, met, missing
    total = 0.0
    for t in required:
        hit = ctx.tech_level(t)
        if hit:
            total += LEVEL_WEIGHT.get(hit[1], 0.85)
            met.append(f"{t} ({LEVEL_LABEL.get(hit[1], hit[1])})")
        else:
            missing.append(t)
    c.fraction = total / len(required)
    c.notes.append(f"Você tem {len(met)} de {len(required)} tecnologias pedidas.")
    if not ctx.has_resume:
        c.notes.append("Sem currículo principal cadastrado: nenhuma tecnologia pôde ser confirmada.")
    return c, met, missing


def _seniority(f: dict, ctx: FitContext, attention: list[str]) -> Component:
    p = ctx.profile
    c = Component("seniority", "Senioridade e experiência", WEIGHTS["seniority"], 1.0)
    sen, years = f.get("seniority"), f.get("years_required")
    wanted = set(p.seniorities)
    key = sen or "sem_senioridade"
    if sen in ("pleno", "senior_plus"):
        c.fraction = 0.2
        c.notes.append(f"Nível {SENIORITY_LABEL[sen]}.")
    elif wanted and key not in wanted:
        c.fraction = 0.3
        c.notes.append(f"Nível {SENIORITY_LABEL.get(sen, sen)}, que você não marcou.")
    elif sen is None:
        c.fraction = 0.7  # a maioria das vagas reais não diz o nível; não informado ≠ garantido júnior
        c.notes.append("Nível não informado na vaga.")
    else:
        c.notes.append(f"Nível {SENIORITY_LABEL.get(sen, 'não informado')}.")
    if years:
        have = ctx.experience_months / 12
        if years > p.max_years_required:
            c.fraction = min(c.fraction, max(0.0, 1 - (years - p.max_years_required) / 3))
            c.notes.append(f"Pede {years} ano(s) de experiência; seu limite é {p.max_years_required}.")
        elif years > have + 0.01:
            c.fraction = min(c.fraction, 0.75)
            c.notes.append(f"Pede {years} ano(s) de experiência; você tem cerca de {have:.1f} registrado(s) no currículo.")
    if (sen == "estagio" or f.get("contract") == "estagio") and "cursando" not in ctx.education:
        if "a_iniciar" in ctx.education:
            attention.append("Estágio costuma exigir matrícula ativa; seu curso está com início previsto "
                             "(você decidiu buscar mesmo assim, sem perder pontos).")
        elif ctx.education:
            attention.append("Estágio costuma exigir matrícula ativa, e nenhuma formação está como \"cursando\".")
    return c


def _place(f: dict, ctx: FitContext) -> Component:
    p = ctx.profile
    c = Component("place", "Local e modalidade", WEIGHTS["place"], 0.6)
    mod, city = f.get("modality"), f.get("city")
    if mod and p.modalities and mod not in p.modalities:
        c.fraction = 0.3
        c.notes.append(f"{MODALITY_LABEL[mod]}, modalidade que você não marcou.")
    elif mod == "remoto":
        c.fraction = 1.0 if p.accept_remote_brazil else 0.2
        c.notes.append("Remota.")
    elif city and _in_locations(city, p):
        c.fraction = 1.0
        c.notes.append(f"{MODALITY_LABEL.get(mod, 'Modalidade não informada')} em {city}.")
    elif city and not p.locations:
        c.notes.append(f"Em {city}. Você ainda não escolheu cidades no Perfil.")
    elif city:
        c.fraction = 0.5 if p.allow_region_expansion else 0.0
        c.notes.append(f"Em {city}, fora das cidades escolhidas.")
    else:
        c.notes.append("Local ou modalidade não informados com clareza.")
    return c


def _differentials(f: dict, ctx: FitContext) -> tuple[Component, list[str], list[str]]:
    c = Component("differentials", "Diferenciais", WEIGHTS["differentials"], 1.0)
    diff = f.get("differential_techs", [])
    met = [t for t in diff if ctx.tech_level(t)]
    missing = [t for t in diff if not ctx.tech_level(t)]
    if diff:
        c.fraction = 0.25 + 0.75 * len(met) / len(diff)
        c.notes.append(f"{len(met)} de {len(diff)} diferenciais atendidos.")
    else:
        c.notes.append("Sem diferenciais técnicos listados.")
    return c, met, missing


_COMPLETED = re.compile(r"(superior completo|graduacao completa|formad[oa] em|ensino superior completo|"
                        r"bacharelado completo|bachelor'?s degree|degree in)")
_ENROLLED = re.compile(r"(cursando|estudante de|graduacao em andamento|matriculad[oa]|estar cursando|"
                       r"cursando ensino superior)")
_SEMESTER = re.compile(r"(a partir do|minimo|no minimo|apartir do)\s*(\d)\s*[oº°]?\s*(semestre|periodo|ano)|"
                       r"ultimo ano|ultimos semestres")


def _education(f: dict, ctx: FitContext) -> Component:
    c = Component("education", "Formação", WEIGHTS["education"], 1.0)
    text = fold(f"{f.get('requirements', '')}\n{f.get('other', '')}")
    st = ctx.education
    if _COMPLETED.search(text):
        if "concluido" in st:
            c.notes.append("Pede curso superior completo: atendido.")
        else:
            c.fraction = 0.2
            c.notes.append("Pede curso superior completo, que não consta como concluído no currículo.")
    elif _SEMESTER.search(text):
        if "cursando" in st:
            c.fraction = 0.7
            c.notes.append("Pede semestre/ano mínimo do curso: confira se você atende.")
        else:
            c.fraction = 0.5
            c.notes.append("Pede semestre/ano mínimo do curso, e nenhuma formação está em andamento.")
    elif _ENROLLED.search(text):
        if "cursando" in st or "concluido" in st:
            c.notes.append("Pede estar cursando: atendido.")
        elif "a_iniciar" in st:
            c.notes.append("Pede estar cursando: seu curso tem início previsto (sem perder pontos, por decisão sua).")
        else:
            c.fraction = 0.4
            c.notes.append("Pede estar cursando, e nenhuma formação está em andamento.")
    else:
        c.notes.append("Sem exigência de formação identificada.")
    return c


_LANG_REQ = [
    ("ingles", re.compile(r"ingles\s*(?:\(|:|-|em nivel|nivel)?\s*(fluente|avancado|intermediario|basico|tecnico)")),
    ("ingles", re.compile(r"(fluent|advanced|intermediate|basic) english|english\s*\(?(fluent|advanced|intermediate)")),
    ("espanhol", re.compile(r"espanhol\s*(?:\(|:|-|em nivel|nivel)?\s*(fluente|avancado|intermediario|basico)")),
]
_EN_MAP = {"fluent": "fluente", "advanced": "avancado", "intermediate": "intermediario", "basic": "basico"}


def _language(f: dict, ctx: FitContext) -> Component:
    c = Component("language", "Idioma", WEIGHTS["language"], 1.0)
    req_text = fold(f"{f.get('requirements', '')}\n{f.get('other', '')}")
    needs: dict[str, int] = {}
    for lang, pat in _LANG_REQ:
        for m in pat.finditer(req_text):
            level = next(g for g in m.groups() if g)
            level = _EN_MAP.get(level, level)
            needs[lang] = max(needs.get(lang, 0), LANG_ORDER[level])
    if "ingles" not in needs and re.search(r"(?<![a-z])ingles(?![a-z])", req_text):
        needs["ingles"] = 1
    if f.get("english"):
        needs["ingles"] = max(needs.get("ingles", 0), 2)
        c.notes.append("Anúncio escrito em inglês.")
    if not needs:
        c.notes.append("Sem exigência de idioma identificada.")
        return c
    worst = 1.0
    names = {1: "básico", 2: "intermediário", 3: "avançado", 4: "fluente", 5: "nativo"}
    for lang, need in needs.items():
        have = ctx.languages.get(lang, 0)
        gap = need - have
        frac = 1.0 if gap <= 0 else 0.5 if gap == 1 else 0.0
        worst = min(worst, frac)
        label = "Inglês" if lang == "ingles" else "Espanhol"
        status = "atendido" if gap <= 0 else f"você declarou {names.get(have, 'nenhum')}"
        c.notes.append(f"{label} {names[need]}: {status}.")
    c.fraction = worst
    return c


def _contract(f: dict, ctx: FitContext) -> Component:
    p = ctx.profile
    c = Component("contract", "Contrato e salário", WEIGHTS["contract"], 0.7)
    contract = f.get("contract")
    if contract is None:
        c.notes.append("Tipo de contrato não informado.")
    elif not p.contract_types:
        c.notes.append(f"Contrato {CONTRACT_LABEL[contract]}. Você ainda não escolheu os tipos de contrato no Perfil.")
    elif contract in p.contract_types:
        c.fraction = 1.0
        c.notes.append(f"Contrato {CONTRACT_LABEL[contract]}.")
    else:
        c.fraction = 0.0
        c.notes.append(f"Contrato {CONTRACT_LABEL[contract]}, que você não marcou.")
    smax = f.get("salary_max")
    if p.min_salary and smax and smax < p.min_salary:
        c.fraction /= 2
        c.notes.append(f"Salário informado (até R$ {smax:,.0f}) abaixo do seu mínimo.".replace(",", "."))
    return c


# ---------------------------------------------------------------- nota final

def _cap(main: str, f: dict, ctx: FitContext, avoided_any: bool) -> tuple[int, str] | None:
    """Teto da nota quando a ATIVIDADE não serve, mesmo com o resto (local, contrato...) batendo.

    Sem teto, uma vaga de suporte que cita Python ou uma vaga sem área definida chegaria à lista
    principal só pelos itens neutros. Os tetos ficam abaixo do mínimo padrão (55).
    """
    prio = set(ctx.profile.priority_categories)
    if main in INFRA_LIKE and AVOID_MAP[main] & set(ctx.profile.avoid_categories):
        return 40, "Nota limitada a 40: o trabalho principal é de uma área que você prefere evitar."
    if prio and main == "frontend" and not ("frontend_estagio" in prio and f.get("seniority") == "estagio"):
        return 50, "Nota limitada a 50: frontend só entra na sua lista principal quando é estágio."
    if main == "outros":
        return 30, "Nota limitada a 30: não parece uma vaga de tecnologia nas áreas que você busca."
    return None


def score(f: dict, ctx: FitContext) -> dict:
    """`f` = fatos normalizados da vaga (ver service.facts_from_normalized). Devolve o fit_details completo."""
    act = classify(f.get("title", ""), f.get("responsibilities", ""), f.get("requirements", ""),
                   f.get("differentials", ""), f.get("other", ""), bool(f.get("structured")))
    attention: list[str] = []
    area = _area(f, ctx, act)
    techs, t_met, t_missing = _techs(f, ctx)
    diff, d_met, d_missing = _differentials(f, ctx)
    comps = [area, techs, _seniority(f, ctx, attention), _place(f, ctx), diff, _education(f, ctx),
             _language(f, ctx), _contract(f, ctx)]
    total = sum(c.points for c in comps)

    penalty = 0
    avoided_any = set().union(*AVOID_MAP.values()) & set(ctx.profile.avoid_categories)
    if act.infra_share > 0.5 and avoided_any:
        penalty = INFRA_PENALTY
        attention.append("A maior parte das responsabilidades é de infraestrutura, suporte ou DevOps.")

    text = f"{f.get('title', '')}\n{f.get('description', '')}"
    plus = [kw for kw in ctx.profile.positive_keywords if contains(text, kw)]
    minus = [kw for kw in ctx.profile.negative_keywords if contains(f.get("description", ""), kw)
             and not contains(f.get("title", ""), kw)]
    kw_adj = max(-5.0, min(5.0, 1.5 * len(plus) - 2.0 * len(minus)))

    value = int(round(max(0.0, min(100.0, total + kw_adj - penalty))))
    cap = _cap(act.main, f, ctx, bool(avoided_any))
    if cap and value > cap[0]:
        value = cap[0]
        attention.append(cap[1])
    block = blocks(f, ctx)
    band = _band(value, ctx.settings)

    gains = [n for c in comps if c.fraction >= 0.99 for n in c.notes[:1]]
    losses = [f"{c.label}: {c.notes[0]}" for c in sorted(comps, key=lambda c: c.points - c.weight)
              if c.fraction < 0.75 and c.notes][:3]
    return {
        "score": value, "band": band, "blocked": bool(block), "blocks": block,
        "category": {"main": act.main, "label": CATEGORY_LABEL.get(act.main, act.main),
                     "distribution": act.distribution, "infra_share": act.infra_share},
        "components": [{"key": c.key, "label": c.label, "weight": c.weight, "points": c.points, "notes": c.notes}
                       for c in comps],
        "required": {"met": t_met, "missing": t_missing},
        "differentials": {"met": d_met, "missing": d_missing},
        "keywords": {"plus": plus, "minus": minus, "points": kw_adj},
        "penalty": penalty, "attention": attention,
        "summary": {"gains": gains[:4], "losses": losses},
    }
