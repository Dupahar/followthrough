"""Internal jobs handled by the API Lambda (run here against SQLite)."""

from followthrough import services as svc
from followthrough.aws.api_handler import _run_job
from followthrough.demo import XRV_SOURCE
from followthrough.models import Study

BOOTSTRAP = {
    "site": {"name": "Pilot Site", "district": "D"},
    "staff": [
        {"login": "Sup1", "name": "Sup", "role": "supervisor"},
        {"login": "hw1", "name": "HW", "role": "health_worker", "supervisor_login": "sup1"},
        {"login": "doc1", "name": "Doc", "role": "doctor"},
    ],
    "thresholds": [{"source": XRV_SOURCE, "base": 0.5}],
}


def test_bootstrap_is_idempotent(session):
    first = _run_job(session, "bootstrap", BOOTSTRAP)
    again = _run_job(session, "bootstrap", BOOTSTRAP)
    assert first["site_id"] == again["site_id"]
    assert sorted(first["created_staff"]) == ["doc1", "hw1", "sup1"] and again["created_staff"] == []
    hw = svc.staff_by_login(session, "HW1")
    assert hw.supervisor_id == svc.staff_by_login(session, "sup1").id
    assert svc.current_threshold(session, first["site_id"], XRV_SOURCE).base == 0.5


def _study(session):
    site_id = _run_job(session, "bootstrap", BOOTSTRAP)["site_id"]
    person = svc.register_person(session, site_id=site_id, external_ref="A", display_name="A", age_years=30)
    study = svc.register_study(session, person_id=person.id, view="PA")
    return svc.begin_upload(session, study_id=study.id, extension="png", token="tok")


SUMMARY = {
    "source": XRV_SOURCE,
    "model_version": "v",
    "quality_ok": True,
    "score": 0.8,
    "top_finding": "Consolidation",
    "findings": {"Consolidation": 0.8},
}


def test_ai_result_job_opens_case(session):
    study = _study(session)
    out = _run_job(
        session,
        "ai_result",
        {"study_id": study.id, "image_key": study.image_uri, "summary": SUMMARY, "heatmap_key": None},
    )
    case = svc.get(session, svc.Case, out["case_id"])
    assert case.state == "flagged" and study.status == "read"


def test_ai_result_for_stale_key_is_rejected(session):
    study = _study(session)
    try:
        _run_job(session, "ai_result", {"study_id": study.id, "image_key": "uploads/1/1/old.png", "summary": SUMMARY})
    except svc.Conflict:
        pass
    else:
        raise AssertionError("expected Conflict")


def test_missing_threshold_marks_study_failed(session):
    study = _study(session)
    summary = {**SUMMARY, "source": "unknown-reader"}
    out = _run_job(session, "ai_result", {"study_id": study.id, "image_key": study.image_uri, "summary": summary})
    assert out["case_id"] is None
    assert session.get(Study, study.id).status == "failed" and "no threshold" in study.error


def test_study_failed_job(session):
    study = _study(session)
    _run_job(session, "study_failed", {"image_key": study.image_uri, "error": "Reader failed: boom"})
    assert study.status == "failed" and study.error == "Reader failed: boom"


def test_seed_demo_job_runs_once(session):
    first = _run_job(session, "seed_demo", {"logins": {"doctor": "demo-doctor"}, "people": 5})
    assert first["created"] and svc.staff_by_login(session, "demo-doctor") is not None
    assert _run_job(session, "seed_demo", {})["created"] is False


def test_duplicate_ai_result_is_idempotent(session):
    """S3 can deliver an upload event twice; the second result must not fail the study."""
    study = _study(session)
    event = {"study_id": study.id, "image_key": study.image_uri, "summary": SUMMARY, "heatmap_key": None}
    first = _run_job(session, "ai_result", event)
    second = _run_job(session, "ai_result", event)
    assert first == second and first["case_id"] is not None
    assert study.status == "read" and study.error is None


def test_adding_staff_does_not_create_a_site_from_a_typo(session):
    _run_job(session, "bootstrap", BOOTSTRAP)
    typo = {"site": {"name": "Pilot Sight"}, "staff": [{"login": "new1", "name": "N", "role": "doctor"}]}
    try:
        _run_job(session, "bootstrap", {**typo, "create_site": False})
    except svc.NotFound:
        pass
    else:
        raise AssertionError("expected NotFound")
    assert svc.staff_by_login(session, "new1") is None


def test_case_feed_has_no_personal_data_and_resumes_from_a_cursor(session):
    study = _study(session)
    _run_job(session, "ai_result", {"study_id": study.id, "image_key": study.image_uri, "summary": SUMMARY})
    feed = _run_job(session, "case_feed", {"after_event_id": 0})
    (case,) = feed["cases"]
    assert (
        case["state"] == "flagged" and case["owner_role"] == "doctor" and case["open"] and case["site"] == "Pilot Site"
    )
    assert case["due_at"].endswith("Z") and feed["cursor"] > 0 and not feed["more"]
    # Nothing that identifies the person, and nothing about the result.
    assert set(case) == {
        "case_id",
        "site_id",
        "site",
        "state",
        "outcome",
        "owner_role",
        "due_at",
        "escalation_level",
        "lost_from",
        "open",
    }
    # Nothing new since the cursor: an empty batch that keeps the cursor.
    assert _run_job(session, "case_feed", {"after_event_id": feed["cursor"]}) == {
        "cases": [],
        "cursor": feed["cursor"],
        "more": False,
    }
