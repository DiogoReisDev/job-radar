"""API local. Dados FICTÍCIOS (TESTE)."""

import pytest
from fastapi.testclient import TestClient

from job_radar.api.server import TOKEN_HEADER, create_app

TOKEN = "token-de-teste"


@pytest.fixture
def client(config):
    return TestClient(create_app(config, TOKEN, static_dir=None))


@pytest.fixture
def auth():
    return {TOKEN_HEADER: TOKEN}


def test_health_is_public_everything_else_needs_token(client, auth):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers={TOKEN_HEADER: "errado"}).status_code == 401
    assert client.get("/api/profile", headers=auth).status_code == 200


def test_profile_put_get(client, auth):
    profile = client.get("/api/profile", headers=auth).json()["profile"]
    profile["personal"]["full_name"] = "Pessoa Teste"
    profile["min_salary"] = 2500
    r = client.put("/api/profile", json=profile, headers=auth)
    assert r.status_code == 200 and r.json()["updated_at"]
    again = client.get("/api/profile", headers=auth).json()
    assert again["profile"]["personal"]["full_name"] == "Pessoa Teste"
    assert again["profile"]["min_salary"] == 2500


def test_profile_validation_error(client, auth):
    profile = client.get("/api/profile", headers=auth).json()["profile"]
    profile["modalities"] = ["teletransporte"]
    assert client.put("/api/profile", json=profile, headers=auth).status_code == 422


def test_resume_flow(client, auth):
    r = client.post("/api/resumes", json={"name": "Backend (TESTE)"}, headers=auth)
    assert r.status_code == 201
    rid = r.json()["id"]
    assert r.json()["is_primary"] is True
    r2 = client.post("/api/resumes", json={"name": "QA (TESTE)"}, headers=auth).json()
    assert client.post(f"/api/resumes/{r2['id']}/primary", headers=auth).status_code == 204
    listed = client.get("/api/resumes", headers=auth).json()
    assert [x["is_primary"] for x in listed] == [True, False] and listed[0]["id"] == r2["id"]
    assert client.delete(f"/api/resumes/{rid}", headers=auth).status_code == 204
    assert client.delete(f"/api/resumes/{rid}", headers=auth).status_code == 404


def test_settings_sources_companies(client, auth):
    s = client.get("/api/settings", headers=auth).json()
    s["per_platform_limit"] = 5
    assert client.put("/api/settings", json=s, headers=auth).json()["per_platform_limit"] == 5
    s["fit_bands"] = {"excellent": 50, "good": 60, "intermediate": 40}
    assert client.put("/api/settings", json=s, headers=auth).status_code == 422

    assert client.patch("/api/sources/indeed", json={"enabled": False}, headers=auth).status_code == 204
    src = {x["id"]: x for x in client.get("/api/sources", headers=auth).json()}
    assert src["indeed"]["enabled"] is False
    assert client.patch("/api/sources/xyz", json={"enabled": False}, headers=auth).status_code == 404

    new = {"company": "Empresa Teste", "ats": "lever", "board": "empresa-teste", "enabled": True}
    assert client.post("/api/companies", json=new, headers=auth).status_code == 201
    assert client.post("/api/companies", json=new, headers=auth).status_code == 409


def test_status_reports_version(client, auth):
    body = client.get("/api/status", headers=auth).json()
    assert body["version"] and body["db_version"] >= 1


def test_search_terms_preview_does_not_save(client, auth):
    before = client.get("/api/profile", headers=auth).json()
    profile = {**before["profile"], "positive_keywords": ["JS"]}
    r = client.post("/api/profile/search-terms", json=profile, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["from_keywords"] == ["Estágio JavaScript", "JavaScript Júnior"]
    assert "JavaScript Júnior" in body["terms"]
    assert client.get("/api/profile", headers=auth).json() == before


def test_import_resume_file_saves_new_version_without_logging_content(client, auth, caplog):
    import base64
    import logging

    text = ("EXPERIÊNCIA\nEstagiário TESTE - Empresa Sigilosa Teste\n01/2024 - Atual\n\n"
            "HABILIDADES\nPython (intermediário), SQL\n").encode()
    body = {"filename": "Meu Currículo TESTE.txt", "content_b64": base64.b64encode(text).decode()}
    with caplog.at_level(logging.INFO):
        r = client.post("/api/resumes/import", json=body, headers=auth)
    assert r.status_code == 201
    out = r.json()
    assert out["resume"]["name"] == "Meu Currículo TESTE"
    techs = {t["name"]: t["level"] for t in out["resume"]["data"]["technologies"]}
    assert techs == {"Python": "intermediario", "SQL": "basico"}
    assert out["found"]["experiencias"] == 1 and out["warnings"]
    assert any(x["id"] == out["resume"]["id"] for x in client.get("/api/resumes", headers=auth).json())
    assert "Sigilosa" not in caplog.text and "Python (intermediário)" not in caplog.text


def test_import_resume_rejects_bad_file(client, auth):
    import base64

    body = {"filename": "cv.doc", "content_b64": base64.b64encode(b"x" * 50).decode()}
    r = client.post("/api/resumes/import", json=body, headers=auth)
    assert r.status_code == 400 and "Word antigo" in r.json()["detail"]
    r = client.post("/api/resumes/import", json={"filename": "cv.txt", "content_b64": "@@@"}, headers=auth)
    assert r.status_code == 400


def test_resume_file_routes(config, caplog):
    """Anexar, renomear, mostrar na pasta e remover; o nome do arquivo não vai para o log."""
    import base64
    import logging

    shown = []
    app = create_app(config, "segredo-teste", show_file=lambda p: shown.append(p) or True)
    c = TestClient(app, headers={TOKEN_HEADER: "segredo-teste"})
    body = {"filename": "Fulano_TESTE_QA.pdf", "content_b64": base64.b64encode(b"%PDF-1.4 TESTE").decode()}
    with caplog.at_level(logging.DEBUG):
        rid = c.post("/api/resumes", json={"name": "QA TESTE"}).json()["id"]
        assert c.post(f"/api/resumes/{rid}/file/show").status_code == 400  # ainda sem arquivo
        r = c.put(f"/api/resumes/{rid}/file", json=body)
        assert r.status_code == 200 and r.json()["file"]["name"] == "Fulano_TESTE_QA.pdf"
        assert c.post(f"/api/resumes/{rid}/file/show").json() == {"shown": True}
        assert shown[0].read_bytes() == b"%PDF-1.4 TESTE"
        renamed = c.post(f"/api/resumes/{rid}/file/name", json={"filename": "Outro TESTE"}).json()
        assert renamed["file"]["name"] == "Outro TESTE.pdf"
        assert c.delete(f"/api/resumes/{rid}/file").json()["file"] is None
    assert "Fulano_TESTE" not in "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("job_radar"))
    assert c.put(f"/api/resumes/{rid}/file", json={**body, "filename": "x.exe"}).status_code == 400
    assert c.put("/api/resumes/999/file", json=body).status_code == 404


def test_import_docx_keeps_the_file_for_sending(config):
    import base64
    import io
    import zipfile

    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        text = "Currículo TESTE com Python. " * 5
        z.writestr("word/document.xml", f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p>'
                                        "</w:body></w:document>")
    c = TestClient(create_app(config, "segredo-teste"), headers={TOKEN_HEADER: "segredo-teste"})
    r = c.post("/api/resumes/import", json={"filename": "CV_TESTE.docx",
                                            "content_b64": base64.b64encode(buf.getvalue()).decode()})
    assert r.status_code == 201 and r.json()["resume"]["file"]["name"] == "CV_TESTE.docx"
