"""Motor de busca com conectores FICTÍCIOS (TESTE). Nenhum acesso à rede."""

from __future__ import annotations

import time

import pytest

from job_radar.connectors.demo import DemoConnector
from job_radar.db import run_repo
from job_radar.net.http import HttpClient
from job_radar.pipeline.engine import EngineError, SearchEngine


def http_factory(_settings):
    return HttpClient()


def make_engine(db, config, connectors, **kw) -> SearchEngine:
    eng = SearchEngine(db, config, connectors=lambda: connectors, http_factory=http_factory, **kw)
    eng.start_background()
    return eng


def wait_for(pred, timeout=10.0, step=0.02):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(step)
    raise AssertionError("condição não atingida a tempo")


def run_status(eng):
    snap = eng.snapshot()
    return snap["run"]["status"] if snap["run"] else None


def by_id(snap):
    return {s["id"]: s for s in snap["sources"]}


@pytest.fixture
def engines():
    created: list[SearchEngine] = []
    yield created
    for e in created:
        e.shutdown(timeout=5)


def test_full_run_collects_everything(db, config, engines):
    a = DemoConnector("t_a", "A", pages=3, per_page=4, delay_s=0.01, terms=2)
    b = DemoConnector("t_b", "B", pages=2, per_page=2, delay_s=0.01, terms=1, report_total=False)
    eng = make_engine(db, config, [a, b])
    engines.append(eng)
    run_id = eng.start()
    wait_for(lambda: run_status(eng) == "done")
    s = by_id(eng.snapshot())
    assert s["t_a"]["status"] == "concluida" and s["t_a"]["collected"] == 3 * 4 * 2
    assert s["t_a"]["percent"] == 100 and s["t_a"]["tasks_done"] == s["t_a"]["tasks_total"] == 6
    assert s["t_b"]["collected"] == 4 and s["t_b"]["total_known"] is False
    assert run_repo.task_counts(db, run_id) == {"done": 8}
    assert all(p["title"].startswith("[TESTE]") for p in eng.postings(run_id, limit=200))


def test_failures_are_isolated(db, config, engines):
    ok = DemoConnector("t_ok", "OK", pages=2, per_page=3, delay_s=0.01, terms=1)
    blocked = DemoConnector("t_bloq", "Bloqueada", delay_s=0.01, blocked=True, terms=2)
    failing = DemoConnector("t_falha", "Falha", pages=3, delay_s=0.01, fail_on_page=1, terms=4)
    flaky = DemoConnector("t_meia", "Meia", pages=3, per_page=1, delay_s=0.01, fail_on_page=3, terms=1)
    eng = make_engine(db, config, [ok, blocked, failing, flaky])
    engines.append(eng)
    eng.start()
    wait_for(lambda: run_status(eng) == "done")
    s = by_id(eng.snapshot())
    assert s["t_ok"]["status"] == "concluida" and s["t_ok"]["collected"] == 6
    assert s["t_bloq"]["status"] == "bloqueada" and "recusou" in s["t_bloq"]["last_error"]
    # Só as tarefas que já estavam em andamento (concorrência 2) chegam a rodar; o resto é pulado.
    assert blocked.calls <= 2
    assert run_repo.task_counts(db, eng.snapshot()["run"]["id"]).get("pending", 0) == 0
    assert s["t_falha"]["status"] == "erro" and "falhas seguidas" in s["t_falha"]["last_error"]
    assert s["t_meia"]["status"] == "concluida" and s["t_meia"]["errors"] == 1 and s["t_meia"]["collected"] == 2
    assert eng.snapshot()["totals"]["sources_finished"] == 4


def test_unknown_total_has_no_percentage_while_running(db, config, engines):
    slow = DemoConnector("t_lenta", "Lenta", pages=6, delay_s=0.15, terms=1, report_total=False)
    eng = make_engine(db, config, [slow])
    engines.append(eng)
    eng.start()
    wait_for(lambda: by_id(eng.snapshot())["t_lenta"]["tasks_done"] >= 1)
    src = by_id(eng.snapshot())["t_lenta"]
    assert src["status"] == "coletando" and src["percent"] is None
    eng.stop()


def test_pause_and_resume_continue_without_redoing(db, config, engines):
    conn = DemoConnector("t_p", "P", pages=6, per_page=2, delay_s=0.08, terms=2)
    eng = make_engine(db, config, [conn], pause_grace_s=0.0)
    engines.append(eng)
    run_id = eng.start()
    wait_for(lambda: by_id(eng.snapshot())["t_p"]["tasks_done"] >= 3)
    eng.pause()
    snap = eng.snapshot()
    assert snap["run"]["status"] == "paused" and by_id(snap)["t_p"]["status"] == "pausada"
    counts = run_repo.task_counts(db, run_id)
    assert "running" not in counts  # nada ficou preso como "em andamento"
    done_before = counts["done"]
    collected_before = by_id(snap)["t_p"]["collected"]
    time.sleep(0.3)
    assert by_id(eng.snapshot())["t_p"]["collected"] == collected_before  # pausado = parado

    eng.resume()
    wait_for(lambda: run_status(eng) == "done")
    s = by_id(eng.snapshot())["t_p"]
    assert s["collected"] == 6 * 2 * 2 and s["status"] == "concluida"
    assert run_repo.task_counts(db, run_id) == {"done": 12}
    assert done_before >= 3


def test_paused_search_survives_restart(db, config, engines):
    conn = DemoConnector("t_r", "R", pages=5, per_page=1, delay_s=0.05, terms=1)
    eng1 = make_engine(db, config, [conn], pause_grace_s=0.0)
    run_id = eng1.start()
    wait_for(lambda: by_id(eng1.snapshot())["t_r"]["tasks_done"] >= 2)
    eng1.shutdown()  # fechar o app pausa e salva
    assert run_repo.get_run(db, run_id)["status"] == "paused"

    eng2 = make_engine(db, config, [conn])
    engines.append(eng2)
    eng2.resume()
    wait_for(lambda: run_status(eng2) == "done")
    assert by_id(eng2.snapshot())["t_r"]["collected"] == 5


def test_crash_recovery_marks_running_as_paused(db, config):
    run_id = run_repo.create_run(db, {}, [{"id": "x", "name": "X"}], [("x", {"query": {"term": "t"}, "page": 1}, "k")])
    task = run_repo.claim_task(db, run_id, "x")
    assert task is not None
    assert run_repo.recover_interrupted(db) == 1
    assert run_repo.get_run(db, run_id)["status"] == "paused"
    assert run_repo.task_counts(db, run_id) == {"pending": 1}


def test_stop_keeps_results_and_allows_new_search(db, config, engines):
    conn = DemoConnector("t_s", "S", pages=10, per_page=1, delay_s=0.05, terms=1)
    eng = make_engine(db, config, [conn])
    engines.append(eng)
    run_id = eng.start()
    wait_for(lambda: by_id(eng.snapshot())["t_s"]["collected"] >= 2)
    eng.stop()
    snap = eng.snapshot()
    assert snap["run"]["status"] == "stopped" and by_id(snap)["t_s"]["status"] == "interrompida"
    counts = run_repo.task_counts(db, run_id)
    assert "pending" not in counts and "running" not in counts
    assert len(eng.postings(run_id)) >= 2
    with pytest.raises(EngineError):
        eng.resume()
    new_id = eng.start()
    assert new_id != run_id
    eng.stop()


def test_clear_only_removes_temporary_run_data(db, config, engines):
    conn = DemoConnector("t_c", "C", pages=2, per_page=2, delay_s=0.01, terms=1)
    eng = make_engine(db, config, [conn])
    engines.append(eng)
    run_id = eng.start()
    with pytest.raises(EngineError, match="Interrompa"):
        eng.clear(run_id)
    wait_for(lambda: run_status(eng) == "done")
    history = run_repo.postings_total(db)
    eng.clear(run_id)
    assert run_repo.get_run(db, run_id) is None
    assert run_repo.task_counts(db, run_id) == {}
    assert run_repo.postings_total(db) == history == 4  # histórico permanente fica


def test_cannot_start_twice_or_while_paused(db, config, engines):
    conn = DemoConnector("t_d", "D", pages=10, per_page=1, delay_s=0.05, terms=1)
    eng = make_engine(db, config, [conn], pause_grace_s=0.0)
    engines.append(eng)
    eng.start()
    with pytest.raises(EngineError, match="andamento"):
        eng.start()
    eng.pause()
    with pytest.raises(EngineError, match="pausada"):
        eng.start()
    eng.stop()
    assert run_status(eng) == "stopped"


def test_no_sources_gives_clear_message(db, config, engines):
    eng = make_engine(db, config, [])
    engines.append(eng)
    with pytest.raises(EngineError, match="Fontes"):
        eng.start()


def test_disabled_real_source_is_not_searched(db, config, engines):
    class FakeReal(DemoConnector):
        is_test = False

    real = FakeReal("greenhouse", "Greenhouse (TESTE)", pages=1, delay_s=0.01, terms=1)
    test_conn = DemoConnector("t_e", "E", pages=1, delay_s=0.01, terms=1)
    config.set_source_enabled("greenhouse", False)
    eng = make_engine(db, config, [real, test_conn])
    engines.append(eng)
    eng.start()
    wait_for(lambda: run_status(eng) == "done")
    assert set(by_id(eng.snapshot())) == {"t_e"}
    assert real.calls == 0


def test_same_posting_twice_is_not_duplicated(db, config):
    run_id = run_repo.create_run(db, {}, [{"id": "x", "name": "X"}],
                                 [("x", {"query": {"term": "t"}, "page": 1}, "k1"),
                                  ("x", {"query": {"term": "u"}, "page": 1}, "k2")])
    row = {"source_job_id": "1", "url": "https://exemplo.invalid/1", "apply_url": None, "title": "[TESTE] Vaga",
           "company": "", "location": "", "description": "", "posted_at": None, "raw": "{}", "is_test": 1}
    t1 = run_repo.claim_task(db, run_id, "x")
    assert run_repo.complete_task(db, t1, [row], None)[0] == 1
    t2 = run_repo.claim_task(db, run_id, "x")
    assert run_repo.complete_task(db, t2, [row], None)[0] == 0
    assert run_repo.postings_total(db) == 1
