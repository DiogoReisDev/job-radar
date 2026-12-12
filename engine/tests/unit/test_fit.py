"""Nota de compatibilidade medida contra vagas FICTÍCIAS rotuladas à mão (tests/data/vagas_rotuladas.json)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from job_radar.intel import fit
from job_radar.intel.normalize import normalize
from job_radar.intel.service import _facts_from_normalized
from job_radar.settings.models import AppSettings, Education, Experience, Language, Profile, ResumeData, Technology
from profiles_teste import filled_profile

DATA = json.loads((Path(__file__).parent.parent / "data" / "vagas_rotuladas.json").read_text(encoding="utf-8"))


def make_profile() -> Profile:
    return filled_profile()  # Barueri/Osasco/São Paulo, remoto Brasil, estágio/CLT/trainee


def make_resume() -> ResumeData:
    techs = ["Python", "SQL", "Git", "FastAPI", "PostgreSQL", "React", "TypeScript", "HTML", "CSS", "Node.js"]
    return ResumeData(
        technologies=[Technology(name=t, level="basico") for t in techs],
        languages=[Language(name="Inglês", level="intermediario")],
        education=[Education(course="Curso Teste", status="cursando")],
        experiences=[Experience(company="Empresa Teste", role="Estágio", start="2024-01", end="2024-12")],
    )


def facts_for(v: dict) -> dict:
    n = normalize(title=v["title"], company=v["company"], location=v["location"], description=v["description"],
                  url=f"https://exemplo.invalid/{v['id']}")
    return {**_facts_from_normalized(n), "title": n.title, "description": n.description, "city": n.place.city,
            "modality": n.place.modality, "remote_abroad": n.place.remote_abroad, "seniority": n.seniority,
            "contract": n.contract, "years_required": n.years_required, "salary_min": n.salary_min,
            "salary_max": n.salary_max}


@pytest.fixture(scope="module")
def ctx() -> fit.FitContext:
    return fit.FitContext.build(make_profile(), make_resume(), AppSettings())


@pytest.mark.parametrize("vaga", DATA["vagas"], ids=[v["id"] for v in DATA["vagas"]])
def test_labeled_postings(vaga, ctx):
    d = fit.score(facts_for(vaga), ctx)
    main = not d["blocked"] and d["score"] >= ctx.settings.min_fit_score
    got = "principal" if main else "secundaria"
    why = f"nota {d['score']} ({d['category']['label']}), bloqueios={d['blocks']}, atenção={d['attention']}"
    assert got == vaga["esperado"], why
    if "min" in vaga:
        assert d["score"] >= vaga["min"], why
    if vaga.get("bloqueada"):
        assert d["blocked"], why


def test_details_explain_every_point(ctx):
    d = fit.score(facts_for(DATA["vagas"][0]), ctx)
    assert {c["key"] for c in d["components"]} == set(fit.WEIGHTS)
    assert sum(c["weight"] for c in d["components"]) == 100
    assert d["required"]["met"] and all("básico" in m for m in d["required"]["met"])
    assert d["summary"]["gains"]


def test_no_resume_means_no_tech_credit():
    ctx = fit.FitContext.build(make_profile(), None, AppSettings())
    d = fit.score(facts_for(DATA["vagas"][1]), ctx)
    techs = next(c for c in d["components"] if c["key"] == "techs")
    assert techs["points"] == 0 and d["required"]["missing"]


def test_extra_keywords_add_points_but_not_skills(ctx):
    vaga = DATA["vagas"][2]  # QA com Selenium; o currículo de teste não tem Selenium
    base = fit.score(facts_for(vaga), ctx)
    with_kw = fit.FitContext.build(filled_profile(positive_keywords=["Selenium"]), make_resume(), AppSettings())
    d = fit.score(facts_for(vaga), with_kw)
    assert d["score"] > base["score"]
    assert "Selenium" in d["required"]["missing"]  # palavra-chave não vira competência


def test_internship_without_enrollment_is_flagged_not_penalized():
    resume = make_resume()
    resume.education = [Education(course="Curso Teste", status="a_iniciar", start="2027-01")]
    ctx = fit.FitContext.build(make_profile(), resume, AppSettings())
    d = fit.score(facts_for(DATA["vagas"][0]), ctx)
    edu = next(c for c in d["components"] if c["key"] == "education")
    assert edu["points"] == edu["weight"]
    assert any("matrícula" in a for a in d["attention"])


def test_blank_profile_means_no_preference_yet_not_block_everything():
    """Perfil novo (em branco): nada é bloqueado por cidade/contrato/nível e a nota fica neutra, com dica."""
    ctx = fit.FitContext.build(Profile(), make_resume(), AppSettings())
    facts = {"title": "Desenvolvedor Backend Júnior TESTE", "modality": "presencial", "city": "Curitiba",
             "contract": "pj", "seniority": "junior", "required_techs": ["Python"]}
    assert fit.blocks(facts, ctx) == []
    details = fit.score(facts, ctx)
    notes = " ".join(n for c in details["components"] for n in c["notes"])
    assert "ainda não escolheu cidades" in notes and "ainda não escolheu os tipos de contrato" in notes
    assert "Escolha suas áreas prioritárias" in notes
    assert 40 <= details["score"] <= 85


def test_filled_profile_still_blocks_outside_chosen_cities():
    ctx = fit.FitContext.build(make_profile(), make_resume(), AppSettings())
    assert fit.blocks({"title": "Backend TESTE", "modality": "presencial", "city": "Curitiba"}, ctx)
