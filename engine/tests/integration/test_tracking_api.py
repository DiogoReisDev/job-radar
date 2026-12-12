"""API de candidaturas com conectores FICTÍCIOS (TESTE)."""

import time

import pytest
from fastapi.testclient import TestClient

from job_radar.api.server import TOKEN_HEADER, create_app
from job_radar.connectors.demo import DemoConnector
from job_radar.intel.service import IntelService
from job_radar.net.http import HttpClient
from job_radar.pipeline.engine import SearchEngine

TOKEN = "token-de-teste"
H = {TOKEN_HEADER: TOKEN}


@pytest.fixture
def client(db, config):
    conns = [DemoConnector("t_api", "API (TESTE)", pages=1, per_page=4, delay_s=0.01, terms=1)]
    eng = SearchEngine(db, config, connectors=lambda: conns, http_factory=lambda s: HttpClient(),
                       intel=IntelService(db, config, demo=lambda: True))
    eng.start_background()
    c = TestClient(create_app(config, TOKEN, static_dir=None, engine=eng))
    c.post("/api/search/start", headers=H)
    end = time.monotonic() + 10
    while time.monotonic() < end:
        snap = c.get("/api/search/state", headers=H).json()
        if snap["run"]["status"] == "done":
            break
        time.sleep(0.05)
    yield c
    eng.shutdown(timeout=5)


def all_ids(c):
    return [r["id"] for r in c.get("/api/tracking/opportunities", headers=H).json()["items"]]


def test_tracking_requires_token(client):
    assert client.get("/api/tracking/summary").status_code == 401
    assert client.put("/api/opportunities/1/tracking", json={"status": "enviar"}).status_code == 401


def test_status_flow_counters_and_history_over_api(client):
    ids = all_ids(client)
    assert len(ids) == 4
    r = client.put(f"/api/opportunities/{ids[0]}/tracking", headers=H,
                   json={"status": "enviada", "notes": "Observação (TESTE)",
                         "followup_url": "https://acompanhe.exemplo.invalid/1"})
    assert r.status_code == 200
    d = r.json()
    assert d["tracking"]["status"] == "enviada" and d["tracking"]["notes"] == "Observação (TESTE)"
    assert client.get(f"/api/opportunities/{ids[0]}", headers=H).json()["tracking"]["applied_at"]

    bad = client.put(f"/api/opportunities/{ids[1]}/tracking", headers=H,
                     json={"status": "enviada", "followup_url": "javascript:alert(1)"})
    assert bad.status_code == 422 and "http" in bad.json()["detail"]
    assert client.put(f"/api/opportunities/{ids[1]}/tracking", headers=H, json={"status": "x"}).status_code == 422
    assert client.put("/api/opportunities/999999/tracking", headers=H, json={"status": "enviar"}).status_code == 404

    s = client.get("/api/tracking/summary", headers=H).json()
    assert s["counters"]["enviada"] == 1 and s["counters"]["total"] == 4
    assert s["applied_by_source"][0]["name"] == "API (TESTE)"
    sent = client.get("/api/tracking/opportunities?status=enviada", headers=H).json()
    assert [r["id"] for r in sent["items"]] == [ids[0]] and sent["total"] == 1
    assert client.get("/api/tracking/opportunities?date_from=ontem", headers=H).status_code == 422
    opts = client.get("/api/tracking/options", headers=H).json()
    assert opts["sources"] == [{"id": "t_api", "name": "API (TESTE)"}]


def test_delete_and_bulk_over_api(client):
    ids = all_ids(client)
    r = client.post("/api/opportunities/bulk", headers=H, json={"ids": ids[:2], "action": "archive"})
    assert r.json() == {"updated": 2, "status": "arquivada"}
    assert client.post("/api/opportunities/bulk", headers=H, json={"ids": [], "action": "delete"}).status_code == 422
    assert client.delete(f"/api/opportunities/{ids[2]}?block_future=false", headers=H).json()["deleted"] == 1
    r = client.post("/api/opportunities/bulk", headers=H, json={"ids": [ids[3]], "action": "delete"})
    assert r.json() == {"deleted": 1, "block_future": True}
    assert client.get("/api/tracking/summary", headers=H).json()["orphan_blocks"] == 1
    assert client.delete("/api/tracking/orphan-blocks", headers=H).json() == {"cleared": 1}
    assert client.get("/api/tracking/summary", headers=H).json()["counters"]["total"] == 2
