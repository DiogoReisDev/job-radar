"""Avisos (sininho) de empresas seguidas e busca automática. Vagas e empresas FICTÍCIAS (TESTE)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from job_radar.api.server import TOKEN_HEADER, create_app
from job_radar.db import notify_repo, run_repo
from job_radar.db.connection import now_iso
from job_radar.intel import alerts
from job_radar.intel.normalize import company_norm
from job_radar.pipeline.engine import SearchEngine
from job_radar.settings.models import CompanyIn


def _follow(config, *names: str, enabled: bool = True) -> None:
    for c in config.list_companies():
        config.delete_company(c.id)
    for n in names:
        config.create_company(CompanyIn(company=n, ats="desconhecido", board="", enabled=enabled))


def _run(db) -> int:
    return run_repo.create_run(db, {}, [{"id": "t", "name": "T", "is_test": False}], [])


def _opp(db, run_id: int, company: str, title: str, fit: int, *, state: str = "ativa_confirmada",
         blocked: int = 0, category: str = "backend") -> int:
    with db.tx() as c:
        oid = c.execute(
            "INSERT INTO opportunities(title, company, company_norm, first_found_at, updated_at, best_url, "
            "best_source_id, activity_state, fit_score, fit_blocked, category) "
            "VALUES (?, ?, ?, ?, ?, ?, 't', ?, ?, ?, ?)",
            (title, company, company_norm(company), now_iso(), now_iso(), f"https://teste.invalid/{title}", state,
             fit, blocked, category)).lastrowid
        c.execute("INSERT INTO run_opportunities(run_id, opportunity_id, source_id, added_at) VALUES (?, ?, 't', ?)",
                  (run_id, oid, now_iso()))
    return int(oid)


def test_one_alert_per_followed_company_only_good_open_jobs(db, config):
    _follow(config, "Empresa Teste Alfa", "Beta TESTE S.A.")
    run_id = _run(db)
    _opp(db, run_id, "Empresa Teste Alfa Ltda", "Estágio Backend TESTE", 82)
    _opp(db, run_id, "empresa teste alfa", "QA Júnior TESTE", 74, category="qa")
    _opp(db, run_id, "Empresa Teste Alfa", "Vaga fraca TESTE", 30)                      # nota baixa
    _opp(db, run_id, "Empresa Teste Alfa", "Vaga fechada TESTE", 90, state="expirada")  # encerrada
    _opp(db, run_id, "Empresa Teste Alfa", "PJ TESTE", 90, blocked=1)                   # bloqueada
    _opp(db, run_id, "Outra Empresa TESTE", "Backend TESTE", 95)                        # não seguida
    assert alerts.create_alerts(db, config, run_id) == 1
    [n] = notify_repo.list_recent(db)
    assert n["company"] == "Empresa Teste Alfa"
    assert n["title"] == "Empresa Teste Alfa: 2 vagas compatíveis com o seu perfil (Backend, QA/Testes)"
    assert "Estágio Backend TESTE (nota 82)" in n["body"] and "Abra a Busca" in n["body"]
    assert len(n["opportunity_ids"]) == 2 and notify_repo.unread_count(db) == 1


def test_same_job_is_never_alerted_twice_and_treated_jobs_are_skipped(db, config):
    _follow(config, "Empresa Teste Alfa")
    run1 = _run(db)
    oid = _opp(db, run1, "Empresa Teste Alfa", "Backend TESTE", 80)
    assert alerts.create_alerts(db, config, run1) == 1
    run2 = _run(db)
    with db.tx() as c:  # a mesma vaga aparece de novo na busca seguinte
        c.execute("INSERT INTO run_opportunities(run_id, opportunity_id, source_id, added_at) VALUES (?, ?, 't', ?)",
                  (run2, oid, now_iso()))
    other = _opp(db, run2, "Empresa Teste Alfa", "Dados TESTE", 80)
    with db.tx() as c:  # usuário já marcou "sem interesse"
        c.execute("INSERT INTO tracking(opportunity_id, status, created_at, updated_at) "
                  "VALUES (?, 'sem_interesse', ?, ?)", (other, now_iso(), now_iso()))
    assert alerts.create_alerts(db, config, run2) == 0


def test_unfollowed_company_does_not_alert(db, config):
    _follow(config, "Empresa Teste Alfa", enabled=False)
    run_id = _run(db)
    _opp(db, run_id, "Empresa Teste Alfa", "Backend TESTE", 90)
    assert alerts.create_alerts(db, config, run_id) == 0


def test_company_name_matching():
    same = alerts._same_company
    assert same("xp", "xp investimentos") and same("nubank", "nubank")
    assert not same("xp", "xpto") and not same("", "algo")


def test_mark_read_and_clear(db, config):
    _follow(config, "A TESTE", "B TESTE")
    run_id = _run(db)
    _opp(db, run_id, "A TESTE", "Backend TESTE", 80)
    _opp(db, run_id, "B TESTE", "Backend TESTE 2", 80)
    alerts.create_alerts(db, config, run_id)
    first = notify_repo.list_recent(db)[0]["id"]
    assert notify_repo.mark_read(db, [first]) == 1 and notify_repo.unread_count(db) == 1
    assert notify_repo.mark_read(db, None) == 1 and notify_repo.unread_count(db) == 0
    assert notify_repo.delete_read(db) == 2 and notify_repo.list_recent(db) == []


@pytest.fixture
def client(config):
    return TestClient(create_app(config, "token-TESTE", static_dir=None))


@pytest.fixture
def auth():
    return {TOKEN_HEADER: "token-TESTE"}


def test_api_lists_and_marks_notifications(client, auth, db, config):
    _follow(config, "A TESTE")
    run_id = _run(db)
    _opp(db, run_id, "A TESTE", "Backend TESTE", 80)
    alerts.create_alerts(db, config, run_id)
    body = client.get("/api/notifications", headers=auth).json()
    assert body["unread"] == 1 and body["items"][0]["company"] == "A TESTE"
    assert client.post("/api/notifications/read", json={"ids": None}, headers=auth).json() == {"unread": 0}
    assert client.delete("/api/notifications/read", headers=auth).json() == {"deleted": 1}


# ---------------------------------------------------------------- busca automática

def _engine(db, config) -> SearchEngine:
    return SearchEngine(db, config, connectors=lambda: [])


def _set_hours(config, hours: int) -> None:
    s = config.get_settings()
    s.auto_search_hours = hours
    config.save_settings(s)


def _started(eng, now=None):
    return asyncio.run(eng.maybe_auto_start(now=now))


def test_auto_search_needs_a_previous_manual_search(db, config):
    _set_hours(config, 1)
    assert _started(_engine(db, config)) is None  # nunca buscou: não começa sozinho


def test_auto_search_respects_interval_and_switch(db, config, monkeypatch):
    eng = _engine(db, config)
    run_id = _run(db)
    run_repo.set_run_status(db, run_id, "done")
    calls = []

    async def fake_start():
        calls.append(1)
        return 99

    monkeypatch.setattr(eng, "_start", fake_start)
    _set_hours(config, 12)
    assert _started(eng) is None  # última busca acabou de começar
    later = datetime.now(UTC) + timedelta(hours=13)
    assert _started(eng, now=later) == 99 and calls == [1]
    _set_hours(config, 0)  # desligada
    assert _started(eng, now=later) is None and calls == [1]


def test_auto_search_never_runs_over_a_paused_search(db, config, monkeypatch):
    eng = _engine(db, config)
    run_id = _run(db)
    run_repo.set_run_status(db, run_id, "paused")
    monkeypatch.setattr(eng, "_start", lambda: (_ for _ in ()).throw(AssertionError("não deveria iniciar")))
    _set_hours(config, 1)
    assert _started(eng, now=datetime.now(UTC) + timedelta(hours=5)) is None
