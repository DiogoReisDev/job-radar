"""Gestão de candidaturas: status, ficha, cifragem, contadores, filtros, exclusão e republicações.

Todos os dados são FICTÍCIOS (TESTE); rede simulada; hosts .invalid.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pytest

from job_radar.connectors.base import CollectResult, Connector, Query, RawPosting
from job_radar.db import intel_repo, tracking_repo
from job_radar.db.tracking_repo import Filters
from job_radar.intel.liveness import Verdict
from job_radar.intel.service import IntelService
from job_radar.net.http import HttpClient
from job_radar.pipeline.engine import SearchEngine
from job_radar.tracking.models import BulkIn, TrackingUpdate
from job_radar.tracking.service import TrackingBusy, TrackingError, TrackingService

DESC = ("Responsabilidades\nDesenvolver APIs REST em Python para o time de produto, com testes automatizados, "
        "revisão de código e documentação. Participar de cerimônias ágeis e apoiar a evolução da arquitetura.\n"
        "Requisitos\nPython, SQL e Git. Conhecimento de bancos relacionais e boas práticas de versionamento.\n")


def posting(jid: str, title: str = "[TESTE] Desenvolvedor Python Júnior", company: str = "Empresa São Teste",
            location: str = "São Paulo - SP", description: str = DESC) -> RawPosting:
    return RawPosting(source_job_id=jid, title=title, company=company, location=location, description=description,
                      url=f"https://vagas.exemplo.invalid/{jid}", is_test=True)


class Board(Connector):
    """Fonte FICTÍCIA cujas vagas o teste controla entre uma busca e outra."""

    tier, kind, is_test = 1, "board", True

    def __init__(self, sid: str, postings: list[RawPosting]):
        self.id, self.name, self.postings = sid, f"{sid} (TESTE)", postings

    def build_queries(self, profile, settings):
        return [Query(term="x")]

    async def collect(self, query, page, http):
        return CollectResult(list(self.postings))

    async def validate(self, url, title, http):
        return Verdict("ativa_confirmada", ["[TESTE] estado simulado"])


def wait_for(pred, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return
        time.sleep(0.03)
    raise AssertionError("condição não atingida a tempo")


class Env:
    def __init__(self, db, config, boards):
        self.db = db
        self.boards = boards
        self.engine = SearchEngine(db, config, connectors=lambda: self.boards, http_factory=lambda s: HttpClient(),
                                   intel=IntelService(db, config, demo=lambda: True))
        self.engine.start_background()
        self.tracking = TrackingService(db, self.engine.intel, self.engine.source_names, self.engine.is_running)

    def search(self) -> dict:
        run_id = self.engine.start()
        wait_for(lambda: self.engine.snapshot()["run"]["status"] == "done")
        return self.engine.opportunities(run_id)

    def opp_id(self, view: dict, jid: str) -> int:
        return next(o["id"] for k in ("main", "secondary", "discarded", "handled") for o in view[k]
                    if o["best_url"].endswith(f"/{jid}"))


@pytest.fixture
def env(db, config):
    envs = []

    def make(postings):
        e = Env(db, config, [Board("t_board", postings)])
        envs.append(e)
        return e

    yield make
    for e in envs:
        e.engine.shutdown(timeout=5)


def listed(view: dict, opp_id: int) -> str | None:
    return next((k for k in ("main", "secondary", "discarded", "handled") for o in view[k] if o["id"] == opp_id), None)


# ---------------------------------------------------------------- status e ficha

def test_applied_records_date_platform_links_and_encrypts_notes(env, db):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    d = e.tracking.update(oid, TrackingUpdate(status="enviar"))
    assert d["tracking"]["status"] == "enviar" and d["tracking"]["applied_at"] is None

    d = e.tracking.update(oid, TrackingUpdate(status="enviada", followup_url="https://acompanhe.exemplo.invalid/c/9",
                                              notes="Falei com a recrutadora Fulana (TESTE)."))
    t = d["tracking"]
    assert t["status"] == "enviada" and t["applied_at"] and t["applied_via_source"] == "t_board"
    assert t["applied_via_name"] == "t_board (TESTE)"
    assert t["original_url"] == "https://vagas.exemplo.invalid/1"
    assert t["followup_url"] == "https://acompanhe.exemplo.invalid/c/9" and "Fulana" in t["notes"]
    assert [(h["from_status"], h["to_status"]) for h in d["status_history"]] == [("nova", "enviar"), ("enviar", "enviada")]
    assert all(h["at"] for h in d["status_history"])

    raw = tracking_repo.get_tracking(db, oid)
    assert b"Fulana" not in raw["notes"] and b"acompanhe" not in raw["followup_url"]  # cifrados no disco

    # ficha tem todos os campos pedidos
    for key in ("company", "title", "description", "location_raw", "modality", "seniority", "salary_min",
                "salary_max", "sections", "posted_at", "first_found_at", "best_source_id", "best_url",
                "official_apply_url", "fit_score", "reliability_score", "activity_state", "last_validated_at"):
        assert key in d, key

    # editar só as observações mantém data e plataforma
    later = e.tracking.update(oid, TrackingUpdate(status="enviada", notes="Segunda etapa marcada (TESTE)."))
    assert later["tracking"]["applied_at"] == t["applied_at"] and later["tracking"]["followup_url"] == t["followup_url"]
    assert len(later["status_history"]) == 2  # sem mudança de status, sem linha nova
    cleared = e.tracking.update(oid, TrackingUpdate(status="enviada", followup_url="", notes=""))
    assert cleared["tracking"]["followup_url"] == "" and cleared["tracking"]["notes"] == ""


def test_applied_at_accepts_local_time_and_rejects_future_or_bad_links(env):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    d = e.tracking.update(oid, TrackingUpdate(status="enviada", applied_at="2026-12-01T09:30",
                                              applied_via_source="outra_fonte"))
    expected = datetime(2026, 12, 1, 9, 30).astimezone().astimezone(UTC).isoformat()
    assert d["tracking"]["applied_at"] == expected and d["tracking"]["applied_via_source"] == "outra_fonte"
    future = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    with pytest.raises(TrackingError, match="futuro"):
        e.tracking.update(oid, TrackingUpdate(status="enviada", applied_at=future))
    with pytest.raises(TrackingError, match="Data"):
        e.tracking.update(oid, TrackingUpdate(status="enviada", applied_at="ontem"))
    for bad in ("javascript:alert(1)", "ftp://x.invalid/a", "acompanhe.invalid", "https://a b.invalid"):
        with pytest.raises(TrackingError, match="http"):
            e.tracking.update(oid, TrackingUpdate(status="enviada", followup_url=bad))
    with pytest.raises(ValueError):
        TrackingUpdate(status="enviada", notes="x" * 5001)
    with pytest.raises(TrackingError):
        e.tracking.update(oid, TrackingUpdate(status="nova", notes="algo"))


def test_handled_leave_the_search_lists_but_stay_in_history(env, db):
    e = env([posting("1"), posting("2", title="[TESTE] Analista de QA Júnior"),
             posting("3", title="[TESTE] Desenvolvedor Backend Júnior"),
             posting("4", title="[TESTE] Estágio em Automação RPA")])
    view = e.search()
    ids = {j: e.opp_id(view, j) for j in "1234"}
    e.tracking.update(ids["1"], TrackingUpdate(status="enviar"))
    e.tracking.update(ids["2"], TrackingUpdate(status="enviada"))
    e.tracking.update(ids["3"], TrackingUpdate(status="sem_interesse"))
    e.tracking.update(ids["4"], TrackingUpdate(status="arquivada"))
    run_id = e.engine.snapshot()["run"]["id"]
    view = e.engine.opportunities(run_id)
    assert listed(view, ids["1"]) in ("main", "secondary")  # "enviar" continua na lista, com selo
    assert next(o for o in view["main"] + view["secondary"] if o["id"] == ids["1"])["tracking_status"] == "enviar"
    assert {o["id"]: o["reason"] for o in view["handled"]} == {
        ids["2"]: "Candidatura enviada.", ids["3"]: "Você marcou: não tenho interesse.", ids["4"]: "Arquivada."}

    s = e.tracking.summary()
    assert s["counters"] == {"nova": 0, "enviar": 1, "enviada": 1, "sem_interesse": 1, "arquivada": 1, "total": 4}
    assert s["applied_by_source"] == [{"source_id": "t_board", "total": 1, "name": "t_board (TESTE)"}]

    e.engine.clear(run_id)  # limpar a execução não apaga candidaturas
    assert e.tracking.summary()["counters"]["total"] == 4
    assert tracking_repo.get_tracking(db, ids["2"])["status"] == "enviada"

    # nova busca: as tratadas não voltam para a lista principal
    view = e.search()
    assert listed(view, ids["3"]) == "handled" and listed(view, ids["4"]) == "handled"


# ---------------------------------------------------------------- descarte e republicação

def test_discarded_does_not_come_back_when_republished_with_other_id(env):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    e.tracking.update(oid, TrackingUpdate(status="sem_interesse"))
    e.boards[0].postings = [posting("1-novo-id")]  # mesma vaga, outro identificador e outro link
    view = e.search()
    assert e.opp_id(view, "1") == oid  # (best_url continua o primeiro)
    assert listed(view, oid) == "handled" and not view["main"] and not view["secondary"]


def test_delete_with_block_keeps_republication_away_and_reconsider_frees_it(env, db):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    assert e.tracking.delete([oid], block_future=True) == {"deleted": 1, "block_future": True}
    assert intel_repo.get_opportunity(db, oid) is None
    assert e.tracking.summary()["orphan_blocks"] == 1

    e.boards[0].postings = [posting("1b", title="[TESTE] Desenvolvedor Python Jr")]  # republicada, título mudou
    view = e.search()
    new_id = e.opp_id(view, "1b")
    assert new_id != oid and listed(view, new_id) == "handled"
    d = e.tracking.detail(new_id)
    assert d["tracking"]["status"] == "sem_interesse" and d["blocked_future"]
    assert "Republicação" in d["status_history"][-1]["note"]
    assert d["activity_state"] == "nao_verificada"  # não gastou requisição validando
    assert e.tracking.summary()["orphan_blocks"] == 0  # o bloqueio passou para a republicação

    d = e.tracking.update(new_id, TrackingUpdate(status="nova"))  # reconsiderar
    assert d["tracking"]["status"] == "nova" and not d["blocked_future"]
    assert d["status_history"][-1]["note"] == "Reconsiderada."
    run_id = e.engine.snapshot()["run"]["id"]
    assert listed(e.engine.opportunities(run_id), new_id) in ("main", "secondary")


def test_delete_without_block_lets_it_come_back(env):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    e.tracking.update(oid, TrackingUpdate(status="sem_interesse"))
    e.tracking.delete([oid], block_future=False)
    assert e.tracking.summary()["orphan_blocks"] == 0
    view = e.search()
    assert listed(view, e.opp_id(view, "1")) in ("main", "secondary")


def test_different_job_at_same_company_is_not_blocked(env):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    e.tracking.update(oid, TrackingUpdate(status="sem_interesse"))
    e.boards[0].postings = [posting("2", title="[TESTE] Analista de QA Júnior",
                                    description=DESC.replace("APIs REST em Python", "testes de interface"))]
    view = e.search()
    assert listed(view, e.opp_id(view, "2")) in ("main", "secondary")


def test_orphan_blocks_can_be_cleared(env):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    e.tracking.delete([oid])
    assert e.tracking.clear_orphan_blocks() == {"cleared": 1}
    view = e.search()
    assert listed(view, e.opp_id(view, "1")) in ("main", "secondary")


# ---------------------------------------------------------------- massa, filtros e busca

def test_bulk_archive_discard_delete_and_busy_guard(env, db):
    e = env([posting(str(i), title=f"[TESTE] Desenvolvedor Python Júnior {i}") for i in range(1, 6)])
    view = e.search()
    ids = [e.opp_id(view, str(i)) for i in range(1, 6)]
    assert e.tracking.bulk(BulkIn(ids=ids[:2], action="archive")) == {"updated": 2, "status": "arquivada"}
    assert e.tracking.bulk(BulkIn(ids=[ids[2], 999999], action="discard")) == {"updated": 1, "status": "sem_interesse"}
    assert e.tracking.bulk(BulkIn(ids=ids[3:], action="delete", block_future=False))["deleted"] == 2
    c = e.tracking.summary()["counters"]
    assert (c["arquivada"], c["sem_interesse"], c["total"]) == (2, 1, 3)
    with pytest.raises(ValueError):
        BulkIn(ids=[], action="delete")

    e.tracking._busy = lambda: True  # busca rodando
    with pytest.raises(TrackingBusy):
        e.tracking.delete([ids[0]])


def test_history_filters_and_accent_free_text_search(env):
    e = env([posting("1"), posting("2", title="[TESTE] Analista de Automação Júnior", company="Outra Empresa"),
             posting("3", title="[TESTE] Estágio QA", company="Terceira")])
    view = e.search()
    a, b, c = (e.opp_id(view, j) for j in "123")
    e.tracking.update(a, TrackingUpdate(status="enviada", applied_at="2026-11-20T10:00"))
    e.tracking.update(b, TrackingUpdate(status="sem_interesse"))

    def ids(**kw):
        return {r["id"] for r in e.tracking.search(Filters(**kw), 50, 0)["items"]}

    assert ids() == {a, b, c}
    assert ids(status="enviada") == {a} and ids(status="nova") == {c}
    assert ids(company="sao") == {a}  # sem acento acha "São"
    assert ids(title="automacao") == {b} and ids(q="analis") == {b}  # prefixo
    assert ids(q="desenvolvedor junior") == {a} and ids(q="analista estagio") == set()  # todas as palavras
    assert ids(source="t_board") == {a, b, c} and ids(source="outra") == set()
    assert ids(date_to="2026-11-30") == {a}  # data da candidatura
    assert ids(q='"; DROP TABLE x --') == set()  # texto com aspas não quebra a consulta
    cat = e.tracking.search(Filters(), 50, 0)["items"][0]["category"]
    assert ids(category=cat)
    page = e.tracking.search(Filters(), 2, 0)
    assert page["total"] == 3 and len(page["items"]) == 2
    assert e.tracking.search(Filters(), 2, 0)["items"][0]["id"] in (b, c)  # mais recentes primeiro
    with pytest.raises(TrackingError):
        e.tracking.search(Filters(date_from="20/11/2026"), 50, 0)
    opts = e.tracking.options()
    assert opts["sources"] == [{"id": "t_board", "name": "t_board (TESTE)"}]
    assert {s["id"] for s in opts["statuses"]} == {"nova", "enviar", "enviada", "sem_interesse", "arquivada"}


def test_text_index_is_rebuilt_when_out_of_sync(env, db):
    e = env([posting("1")])
    oid = e.opp_id(e.search(), "1")
    with db.tx() as c:
        c.execute("DELETE FROM opportunities_fts WHERE rowid = ?", (oid,))
    assert intel_repo.rebuild_text_index_if_needed(db) == 1
    assert {r["id"] for r in e.tracking.search(Filters(q="python"), 50, 0)["items"]} == {oid}
    assert intel_repo.rebuild_text_index_if_needed(db) == 0
