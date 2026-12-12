"""API de busca + SSE com conectores FICTÍCIOS (TESTE)."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from job_radar.api.server import TOKEN_HEADER, create_app
from job_radar.connectors.demo import DemoConnector
from job_radar.net.http import HttpClient
from job_radar.pipeline.engine import SearchEngine

TOKEN = "token-de-teste"
H = {TOKEN_HEADER: TOKEN}


@pytest.fixture
def engine(db, config):
    conns = [DemoConnector("t_api", "API (TESTE)", pages=2, per_page=2, delay_s=0.02, terms=1)]
    eng = SearchEngine(db, config, connectors=lambda: conns, http_factory=lambda s: HttpClient())
    eng.start_background()
    yield eng
    eng.shutdown(timeout=5)


@pytest.fixture
def client(config, engine):
    return TestClient(create_app(config, TOKEN, static_dir=None, engine=engine))


def wait_done(client, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        snap = client.get("/api/search/state", headers=H).json()
        if snap["run"] and snap["run"]["status"] == "done":
            return snap
        time.sleep(0.05)
    raise AssertionError("busca não terminou")


def test_search_lifecycle_over_api(client):
    assert client.get("/api/search/state", headers=H).json()["run"] is None
    started = client.post("/api/search/start", headers=H)
    assert started.status_code == 200
    assert client.post("/api/search/start", headers=H).status_code in (200, 409)  # 409 se ainda rodando
    snap = wait_done(client)
    assert snap["totals"]["collected"] == 4
    run_id = snap["run"]["id"]
    rows = client.get(f"/api/search/runs/{run_id}/postings", headers=H).json()
    assert len(rows) == 4 and all(r["is_test"] for r in rows)

    r = client.post("/api/search/pause", headers=H)
    assert r.status_code == 409 and "pausar" in r.json()["detail"]
    assert client.delete(f"/api/search/runs/{run_id}", headers=H).json()["run"] is None


def test_events_require_token_in_query(client):
    assert client.get("/api/search/events").status_code == 401
    assert client.get("/api/search/events?token=errado").status_code == 401


def test_events_stream_sends_snapshot(client):
    with client.stream("GET", f"/api/search/events?token={TOKEN}") as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        for line in resp.iter_lines():
            if line.startswith("data: "):
                snap = json.loads(line[6:])
                assert "sources" in snap and "version" in snap
                break
