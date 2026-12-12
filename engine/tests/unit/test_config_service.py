"""Dados de perfil/currículo abaixo são FICTÍCIOS (TESTE)."""

import pytest
from pydantic import ValidationError

from job_radar.db import repositories as repo
from job_radar.db.repositories import NotFound
from job_radar.settings.defaults import DEFAULT_COMPANIES, DEFAULT_SOURCES
from job_radar.settings.models import (
    SUGGESTED_SEARCH_TERMS,
    AppSettings,
    CompanyIn,
    FitBands,
    PersonalData,
    Profile,
    ResumeData,
    ResumeIn,
    Technology,
)
from job_radar.settings.service import ConfigService


def test_new_profile_starts_blank_for_each_user(db):
    svc = ConfigService(db)
    svc.seed()
    profile, updated = svc.get_profile()
    assert updated is None
    assert profile.locations == [] and profile.search_terms == [] and profile.priority_categories == []
    assert profile.seniorities == [] and profile.contract_types == [] and profile.modalities == []
    assert profile.personal.full_name == "" and profile.headline == ""
    assert "QA Júnior" in SUGGESTED_SEARCH_TERMS  # oferecidos na tela, não preenchidos


def test_profile_roundtrip_is_encrypted_on_disk(config, db):
    p = Profile(personal=PersonalData(full_name="Pessoa Teste Fictícia", email="teste@exemplo.invalid"),
                positive_keywords=["python", "Python", " fastapi "])
    config.save_profile(p)
    loaded, updated = config.get_profile()
    assert updated is not None
    assert loaded.personal.full_name == "Pessoa Teste Fictícia"
    assert loaded.positive_keywords == ["python", "fastapi"]  # sem duplicata, sem espaços
    raw, _ = repo.profile_get(db)
    assert b"Pessoa Teste" not in raw and b"exemplo.invalid" not in raw


def test_profile_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        Profile.model_validate({"campo_inventado": 1})


def test_resumes_primary_rules(config):
    a = config.create_resume(ResumeIn(name="Backend (TESTE)"))
    b = config.create_resume(ResumeIn(name="QA (TESTE)"))
    assert a.is_primary and not b.is_primary
    config.set_primary_resume(b.id)
    assert config.primary_resume().id == b.id
    config.delete_resume(b.id)
    assert config.primary_resume().id == a.id  # promovido
    config.delete_resume(a.id)
    assert config.list_resumes() == [] and config.primary_resume() is None


def test_resume_update_and_not_found(config):
    r = config.create_resume(ResumeIn(name="Teste"))
    data = ResumeData(technologies=[Technology(name="Python", level="intermediario")], skills=["SQL", "sql"])
    updated = config.update_resume(r.id, ResumeIn(name="Teste 2", data=data))
    assert updated.name == "Teste 2"
    assert updated.data.technologies[0].level == "intermediario"
    assert updated.data.skills == ["SQL"]
    with pytest.raises(NotFound):
        config.update_resume(9999, ResumeIn(name="x"))
    with pytest.raises(NotFound):
        config.set_primary_resume(9999)


def test_settings_defaults_and_save(config):
    s = config.get_settings()
    assert s.per_platform_limit == 10 and s.min_fit_score == 55
    assert (s.fit_bands.excellent, s.fit_bands.good, s.fit_bands.intermediate) == (85, 70, 55)
    saved = config.save_settings(s.model_copy(update={"per_platform_limit": 7}))
    assert saved.per_platform_limit == 7
    assert config.get_settings().per_platform_limit == 7


def test_settings_validation():
    with pytest.raises(ValidationError):
        FitBands(excellent=70, good=80, intermediate=55)
    with pytest.raises(ValidationError):
        AppSettings(per_platform_limit=0)


def test_settings_ignores_unknown_stored_keys(config, db):
    repo.settings_put_many(db, {"chave_antiga_removida": 123})
    assert config.get_settings().per_platform_limit == 10


def test_sources_seed_is_idempotent_and_keeps_user_choice(config, db):
    assert len(config.list_sources()) == len(DEFAULT_SOURCES)
    config.set_source_enabled("linkedin", False)
    ConfigService(db).seed()  # nova abertura do app
    by_id = {s.id: s for s in config.list_sources()}
    assert by_id["linkedin"].enabled is False
    assert by_id["linkedin"].mode == "assisted"
    with pytest.raises(NotFound):
        config.set_source_enabled("nao_existe", True)


def test_companies_seed_once_and_crud(config, db):
    names = [c.company for c in config.list_companies()]
    assert sorted(names, key=str.lower) == sorted(DEFAULT_COMPANIES, key=str.lower)
    created = config.create_company(CompanyIn(company="Empresa Teste", ats="greenhouse", board="empresateste"))
    with db.tx() as c:
        c.execute("UPDATE company_boards SET verified_at = 'x' WHERE id = ?", (created.id,))
    same = config.update_company(created.id, CompanyIn(company="Empresa Teste 2", ats="greenhouse",
                                                       board="empresateste"))
    assert same.verified_at == "x"  # quadro não mudou: mantém verificação
    changed = config.update_company(created.id, CompanyIn(company="Empresa Teste 2", ats="lever", board="outro"))
    assert changed.verified_at is None  # quadro mudou: precisa verificar de novo
    config.delete_company(created.id)
    ConfigService(db).seed()
    assert len(config.list_companies()) == len(DEFAULT_COMPANIES)  # não recria lista apagada/alterada
