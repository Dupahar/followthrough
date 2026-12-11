from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from conftest import fresh_engine
from fastapi.testclient import TestClient
from PIL import Image

from followthrough import services as svc
from followthrough.api import create_app
from followthrough.config import Settings
from followthrough.demo import XRV_SOURCE, seed

MODEL_DIR = Path(__file__).resolve().parents[1] / "build" / "model"
SAMPLE = Path(__file__).resolve().parents[1] / ".cache" / "samples" / "nih_00000001_000.png"


def make_settings(tmp_path, **overrides) -> Settings:
    base = {
        "auth_mode": "dev",
        "database_url": "sqlite://",
        "db_host": None,
        "db_name": "",
        "db_user": "",
        "region": "ap-south-1",
        "storage": f"local:{tmp_path / 'files'}",
        "model_dir": None,
        "frontend_dir": None,
    }
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def app(tmp_path):
    app = create_app(make_settings(tmp_path), engine=fresh_engine())
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def ids(app):
    return seed(app.state.session_factory, people=25, logins={"doctor": "doc1", "officer": "po1"})


def as_staff(staff_id):
    return {"X-Staff-Id": str(staff_id)}


def test_requires_sign_in(client, ids):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=as_staff(99999)).status_code == 403
    me = client.get("/api/me", headers=as_staff(ids["doctor_id"])).json()
    assert me["role"] == "doctor" and me["site_name"] == "Demo Diagnostic Centre"


def test_doctor_reads_flagged_case(client, ids):
    doc = as_staff(ids["doctor_id"])
    tasks = client.get("/api/tasks", headers=doc).json()
    assert tasks and all(t["state"] == "flagged" for t in tasks)
    case_id = tasks[0]["id"]
    detail = client.get(f"/api/cases/{case_id}", headers=doc).json()
    # Agree/disagree only through the read; a transfer is the only other option.
    assert detail["can_read"] is True and detail["actions_for_me"] == ["transferred"]

    r = client.post(f"/api/cases/{case_id}/read", headers=doc, json={"decision": "agree", "ai_shown_first": True})
    assert r.status_code == 200 and r.json()["state"] == "referred"
    # The actor comes from sign-in, not the body.
    assert client.get(f"/api/cases/{case_id}", headers=doc).json()["reads"][0]["reader_id"] == ids["doctor_id"]

    worker = as_staff(ids["worker_id"])
    detail = client.get(f"/api/cases/{case_id}", headers=worker).json()
    assert "sample_collected" in detail["actions_for_me"]
    r = client.post(f"/api/cases/{case_id}/actions", headers=worker, json={"action": "treatment_started"})
    assert r.status_code == 409


def test_other_site_cannot_see_case(client, app, ids):
    with app.state.session_factory() as s:
        other = svc.create_site(s, name="Elsewhere")
        stranger = svc.create_staff(s, site_id=other.id, name="X", role="doctor")
        s.commit()
    case_id = client.get("/api/tasks", headers=as_staff(ids["doctor_id"])).json()[0]["id"]
    assert client.get(f"/api/cases/{case_id}", headers=as_staff(stranger.id)).status_code == 404
    assert client.get("/api/cases", headers=as_staff(stranger.id)).json() == []


def test_role_checks(client, ids):
    worker = as_staff(ids["worker_id"])
    assert client.post("/api/staff", headers=worker, json={"name": "N", "role": "doctor"}).status_code == 403
    assert client.post("/api/jobs/escalate", headers=worker).status_code == 403
    officer = as_staff(ids["officer_id"])
    r = client.post("/api/staff", headers=officer, json={"name": "New Doc", "role": "doctor", "login": "NewDoc"})
    assert r.status_code == 201 and r.json()["login"] == "newdoc"
    assert (
        client.post(
            "/api/staff", headers=officer, json={"name": "Dup", "role": "doctor", "login": "newdoc"}
        ).status_code
        == 409
    )


def test_thresholds_listed_with_version_in_force(client, ids):
    officer = as_staff(ids["officer_id"])
    client.post("/api/thresholds", headers=officer, json={"source": XRV_SOURCE, "base": 0.55, "note": "recalibrated"})
    rows = [t for t in client.get("/api/thresholds", headers=officer).json() if t["source"] == XRV_SOURCE]
    assert [t["in_force"] for t in rows] == [True, False] and rows[0]["base"] == 0.55


def test_funnel_and_templates(client, ids):
    doc = as_staff(ids["doctor_id"])
    funnel = client.get("/api/funnel", headers=doc).json()
    assert funnel["screened"] > 0 and funnel["reached"]["flagged"] > 0
    templates = client.get("/api/message-templates", headers=doc).json()
    assert {t["id"] for t in templates} >= {"reminder_en", "missed_hi"}


def _png(size=(600, 600)) -> bytes:
    rng = np.random.default_rng(1)
    arr = (rng.normal(128, 50, size[::-1]).clip(0, 255)).astype(np.uint8)
    buf = BytesIO()
    Image.fromarray(arr).save(buf, "PNG")
    return buf.getvalue()


def _upload(client, ids, data: bytes, content_type="image/png"):
    rad = as_staff(ids["radiographer_id"])
    person = client.post(
        "/api/persons", headers=rad, json={"external_ref": "UP-1", "display_name": "Upload Person", "age_years": 50}
    ).json()
    study = client.post("/api/studies", headers=rad, json={"person_id": person["id"], "view": "PA"}).json()
    assert study["status"] == "awaiting_image"
    form = client.post(f"/api/studies/{study['id']}/upload", headers=rad, json={"content_type": content_type}).json()
    assert form["url"] == "/api/local-upload" and form["fields"]["key"].startswith("uploads/")
    # The web app sends the same sign-in with the local upload as with every API call.
    r = client.post(form["url"], headers=rad, data=form["fields"], files={"file": ("x.png", data, content_type)})
    assert r.status_code == 204, r.text
    return client.get(f"/api/studies/{study['id']}", headers=rad).json()


def test_upload_without_reader_marks_study_failed(client, ids):
    study = _upload(client, ids, _png())
    assert study["status"] == "failed" and "No AI reader" in study["error"]


def test_upload_rejects_wrong_type(client, ids):
    rad = as_staff(ids["radiographer_id"])
    person = client.post("/api/persons", headers=rad, json={"external_ref": "T", "display_name": "T"}).json()
    study = client.post("/api/studies", headers=rad, json={"person_id": person["id"], "view": "PA"}).json()
    r = client.post(f"/api/studies/{study['id']}/upload", headers=rad, json={"content_type": "application/pdf"})
    assert r.status_code == 422


@pytest.mark.skipif(not (MODEL_DIR / "trunk.onnx").exists(), reason="run tools/export_model.py first")
def test_upload_end_to_end_with_real_reader(tmp_path):
    app = create_app(make_settings(tmp_path, model_dir=str(MODEL_DIR)), engine=fresh_engine())
    with TestClient(app) as client:
        ids = seed(app.state.session_factory, people=5)
        data = SAMPLE.read_bytes() if SAMPLE.exists() else _png()
        study = _upload(client, ids, data)
        assert study["status"] == "read", study
        detail = client.get(f"/api/cases/{study['case_id']}", headers=as_staff(ids["doctor_id"])).json()
        ai = detail["ai_result"]
        assert ai["source"] == XRV_SOURCE and 0 <= ai["score"] <= 1
        assert ai["heatmap_url"].startswith("/api/local-files/heatmaps/")
        assert client.get(ai["heatmap_url"]).headers["content-type"] == "image/png"
        assert detail["study"]["image_url"].startswith("/api/local-files/uploads/")


@pytest.mark.skipif(not (MODEL_DIR / "trunk.onnx").exists(), reason="run tools/export_model.py first")
def test_unreadable_image_fails_quality(tmp_path):
    app = create_app(make_settings(tmp_path, model_dir=str(MODEL_DIR)), engine=fresh_engine())
    with TestClient(app) as client:
        ids = seed(app.state.session_factory, people=5)
        study = _upload(client, ids, _png(size=(100, 100)))
        assert study["status"] == "read"
        detail = client.get(f"/api/cases/{study['case_id']}", headers=as_staff(ids["radiographer_id"])).json()
        assert detail["state"] == "rejected_quality" and detail["owner_role"] == "radiographer"


@pytest.mark.filterwarnings("ignore:There is no current event loop:DeprecationWarning")  # inside Mangum
def test_jwt_mode_uses_authorizer_claims(tmp_path):
    app = create_app(make_settings(tmp_path, auth_mode="jwt"), engine=fresh_engine())
    try:
        _check_jwt(app)
    finally:
        app.state.engine.dispose()


def _check_jwt(app):
    from mangum import Mangum

    seed(app.state.session_factory, people=3, logins={"doctor": "doc1"})
    handler = Mangum(app, lifespan="off")

    def call(path, claims=None, headers=None):
        event = {
            "version": "2.0",
            "routeKey": "$default",
            "rawPath": path,
            "rawQueryString": "",
            "headers": {"host": "example.test", **(headers or {})},
            "requestContext": {
                "http": {
                    "method": "GET",
                    "path": path,
                    "sourceIp": "1.1.1.1",
                    "protocol": "HTTP/1.1",
                    "userAgent": "t",
                },
                "authorizer": {"jwt": {"claims": claims or {}, "scopes": None}},
                "stage": "$default",
                "requestId": "r",
                "accountId": "1",
                "apiId": "a",
                "domainName": "example.test",
                "domainPrefix": "example",
                "time": "",
                "timeEpoch": 0,
            },
            "isBase64Encoded": False,
        }
        return handler(event, type("Ctx", (), {})())

    assert call("/api/me", {"username": "doc1"})["statusCode"] == 200
    assert call("/api/me", {"username": "stranger"})["statusCode"] == 403
    # The dev header is ignored in jwt mode.
    assert call("/api/me", headers={"x-staff-id": "1"})["statusCode"] == 401
    assert call("/api/dev/staff")["statusCode"] in (401, 404)


def test_every_response_has_a_request_id_and_one_log_line(client, caplog):
    import logging

    with caplog.at_level(logging.INFO, logger="followthrough.api"):
        response = client.get("/api/health")
        missing = client.get("/api/cases/999999", headers={"X-Staff-Id": "1"})
    assert response.status_code == 200 and len(response.headers["X-Request-ID"]) == 32
    assert missing.headers["X-Request-ID"] != response.headers["X-Request-ID"]
    lines = [r for r in caplog.records if r.getMessage() == "request"]
    assert [(r.method, r.route, r.status) for r in lines] == [
        ("GET", "/api/health", 200),
        ("GET", "/api/cases/{case_id}", missing.status_code),
    ]
    assert all(r.duration_ms >= 0 for r in lines)


def test_supervisor_cannot_create_more_powerful_staff(client, ids):
    supervisor, officer = as_staff(ids["supervisor_id"]), as_staff(ids["officer_id"])
    for role in ("supervisor", "programme_officer"):
        r = client.post("/api/staff", headers=supervisor, json={"name": "X", "role": role})
        assert r.status_code == 403, role
    assert (
        client.post("/api/staff", headers=supervisor, json={"name": "HW", "role": "health_worker"}).status_code == 201
    )
    assert client.post("/api/staff", headers=officer, json={"name": "Sup", "role": "supervisor"}).status_code == 201
    assert client.post("/api/staff", headers=officer, json={"name": "   ", "role": "doctor"}).status_code == 422


def _new_study(client, doctor, ref):
    person = client.post("/api/persons", headers=doctor, json={"external_ref": ref, "display_name": "P"}).json()
    return client.post("/api/studies", headers=doctor, json={"person_id": person["id"], "view": "PA"}).json()


def test_partner_result_heatmap_must_belong_to_the_study(client, ids):
    doctor, officer = as_staff(ids["doctor_id"]), as_staff(ids["officer_id"])
    study = _new_study(client, doctor, "HM-1")
    body = {"source": XRV_SOURCE, "model_version": "v1", "score": 0.9, "quality_ok": True}
    url = f"/api/studies/{study['id']}/ai-results"
    # Another site's image, another study's heatmap, and a malformed key are all refused.
    for bad in ("uploads/999/1/secret.png", f"heatmaps/{ids['site_id']}/999999/x.png", "https://example.org/x.png"):
        assert client.post(url, headers=officer, json={**body, "heatmap_uri": bad}).status_code == 422, bad
    good = f"heatmaps/{ids['site_id']}/{study['id']}/partner.png"
    case = client.post(url, headers=officer, json={**body, "heatmap_uri": good})
    assert case.status_code == 201
    # The case page signs the heatmap link, so it must still open.
    detail = client.get(f"/api/cases/{case.json()['id']}", headers=doctor)
    assert detail.status_code == 200 and detail.json()["ai_result"]["heatmap_url"].endswith("partner.png")


def test_oversized_and_blank_input_is_refused_not_a_server_error(client, ids):
    doctor, officer = as_staff(ids["doctor_id"]), as_staff(ids["officer_id"])
    person = {"external_ref": "LEN-1", "display_name": "P"}
    assert client.post("/api/persons", headers=doctor, json={**person, "sex": "x" * 21}).status_code == 422
    assert client.post("/api/persons", headers=doctor, json={**person, "display_name": "   "}).status_code == 422
    study = _new_study(client, doctor, "LEN-2")
    long_source = {"source": "s" * 101, "model_version": "v", "score": 0.5, "quality_ok": True}
    r = client.post(f"/api/studies/{study['id']}/ai-results", headers=officer, json=long_source)
    assert r.status_code == 422


def test_local_upload_needs_sign_in_and_a_real_upload_key(client, ids):
    doctor = as_staff(ids["doctor_id"])
    files = {"file": ("x.png", b"data", "image/png")}
    form = {"key": "uploads/1/1/tok.png", "Content-Type": "image/png"}
    assert client.post("/api/local-upload", data=form, files=files).status_code == 401
    bad_key = {**form, "key": "../../etc/passwd"}
    assert client.post("/api/local-upload", headers=doctor, data=bad_key, files=files).status_code == 422
    bad_type = {**form, "Content-Type": "text/html"}
    assert client.post("/api/local-upload", headers=doctor, data=bad_type, files=files).status_code == 422
