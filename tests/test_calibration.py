from __future__ import annotations

import random

import pytest
from fastapi.testclient import TestClient

from followthrough import calibration as cal
from followthrough.calibration import CalibrationError, Row


def test_wilson_interval_matches_published_values():
    # Newcombe (1998), Statistics in Medicine 17:857, table I: 81/263 -> 0.2553 to 0.3662.
    assert cal.wilson_interval(81, 263) == (0.2553, 0.3662)
    # Edge cases stay inside [0, 1] and are not degenerate.
    low, high = cal.wilson_interval(0, 10)
    assert low == 0.0 and 0.25 < high < 0.32
    low, high = cal.wilson_interval(10, 10)
    assert 0.68 < low < 0.75 and high == 1.0
    assert cal.wilson_interval(0, 0) is None


def test_operating_point_uses_the_triage_rule():
    rows = [Row(0.9, True), Row(0.5, True), Row(0.5, False), Row(0.1, False)]
    point = cal.operating_point(rows, 0.5)  # flagged when score >= threshold, as in triage
    assert (point.tp, point.fn, point.fp, point.tn) == (2, 0, 1, 1)
    assert point.sensitivity == 1.0 and point.specificity == 0.5 and point.flag_rate == 0.75


def test_auc():
    assert cal.auc([Row(0.9, True), Row(0.8, True), Row(0.2, False), Row(0.1, False)]) == 1.0
    assert cal.auc([Row(0.1, True), Row(0.9, False)]) == 0.0
    assert cal.auc([Row(0.5, True), Row(0.5, False)]) == 0.5  # ties count half
    assert cal.auc([Row(0.5, True)]) is None


def test_auc_matches_brute_force():
    rng = random.Random(3)
    rows = [Row(round(rng.random(), 2), rng.random() < 0.3) for _ in range(300)]
    pos = [r.score for r in rows if r.positive]
    neg = [r.score for r in rows if not r.positive]
    brute = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg) / (len(pos) * len(neg))
    assert cal.auc(rows) == round(brute, 4)


def _synthetic(n=2000, prevalence=0.1, seed=1, older_shift=0.0):
    """Positives score higher on average; older positives score lower (as reported for real readers)."""
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        positive = rng.random() < prevalence
        age = rng.randint(15, 85)
        prior = rng.random() < 0.1
        mean = 0.7 if positive else 0.3
        if positive and age >= 60:
            mean -= older_shift
        score = min(1.0, max(0.0, rng.gauss(mean, 0.12)))
        rows.append(Row(round(score, 3), positive, age, prior))
    return rows


def test_recommendation_is_the_highest_threshold_meeting_the_sensitivity_target():
    rows = _synthetic()
    report = cal.calibrate(rows)
    chosen = report["all"]["recommended"]
    assert chosen["sensitivity"] >= 0.9
    next_up = cal.operating_point(rows, chosen["threshold"] + 0.01)
    assert next_up.sensitivity < 0.9  # one step higher misses the target
    assert chosen["meets_targets"] and report["all"]["auc"] > 0.9


def test_subgroup_thresholds_are_suggested_only_when_lower():
    report = cal.calibrate(_synthetic(n=6000, older_shift=0.15))
    rule = cal.suggested_rule(report)
    assert rule["age_60_plus"] is not None and rule["age_60_plus"] < rule["base"]
    assert "prior_tb" in report["subgroups"] or any("prior tb" in w for w in report["warnings"])


def test_warnings_for_small_or_weak_data():
    rows = [Row(0.9, True)] * 5 + [Row(0.9, False)] * 50 + [Row(0.1, False)] * 50  # negatives tie with positives
    report = cal.calibrate(rows)
    assert any("Only 5 confirmed positives" in w for w in report["warnings"])
    assert any("specificity is below the WHO target" in w for w in report["warnings"])


def test_calibration_refuses_one_sided_data():
    with pytest.raises(CalibrationError, match="both confirmed positive and confirmed negative"):
        cal.calibrate([Row(0.9, True), Row(0.8, True)])
    with pytest.raises(CalibrationError, match="sensitivity target"):
        cal.calibrate([Row(0.9, True), Row(0.1, False)], min_sensitivity=0.3)


def test_parse_csv():
    rows = cal.parse_csv("Score,Label,Age,Prior_TB,site\n0.91,positive,64,yes,x\n0.2,0,,,y\n0.55,TRUE,30,no,z\n")
    assert rows == [Row(0.91, True, 64, True), Row(0.2, False, None, False), Row(0.55, True, 30, False)]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("score\n0.5\n", "header"),
        ("score,label\n", "no data rows"),
        ("score,label\nhigh,1\n", "line 2: score 'high' is not a number"),
        ("score,label\n0.5,1\n1.5,0\n", "line 3: score must be between 0 and 1"),
        ("score,label\n0.5,maybe\n", "line 2: label must be"),
        ("score,label,age\n0.5,1,old\n", "line 2: age must be"),
    ],
)
def test_parse_csv_errors_point_at_the_line(text, message):
    with pytest.raises(CalibrationError, match=message):
        cal.parse_csv(text)


# --- API --------------------------------------------------------------------


def _csv(rows):
    return "score,label,age,prior_tb\n" + "\n".join(
        f"{r.score},{int(r.positive)},{r.age_years},{int(r.prior_tb)}" for r in rows
    )


@pytest.fixture
def api(tmp_path):
    from conftest import fresh_engine
    from test_api import make_settings

    from followthrough import services as svc
    from followthrough.api import create_app

    engine = fresh_engine()
    app = create_app(make_settings(tmp_path), engine=engine)
    with app.state.session_factory() as s:
        site = svc.create_site(s, name="Calibration Site")
        officer = svc.create_staff(s, site_id=site.id, name="PO", role="programme_officer")
        worker = svc.create_staff(s, site_id=site.id, name="HW", role="health_worker")
        s.commit()
        ids = {"officer": str(officer.id), "worker": str(worker.id)}
    with TestClient(app) as client:
        yield client, ids
    engine.dispose()


def test_calibrate_endpoint_suggests_a_rule_without_saving(api):
    client, ids = api
    body = {"source": "partner-reader", "csv": _csv(_synthetic(n=3000, older_shift=0.15))}
    response = client.post("/api/thresholds/calibrate", json=body, headers={"X-Staff-Id": ids["officer"]})
    assert response.status_code == 200, response.text
    out = response.json()
    assert out["source"] == "partner-reader" and len(out["all"]["curve"]) == 99
    suggested = out["suggested"]
    assert suggested["base"] == out["all"]["recommended"]["threshold"]
    assert suggested["note"].startswith("Calibrated on 3000 people")
    # Nothing was saved: the officer reviews, then saves through POST /thresholds.
    assert client.get("/api/thresholds", headers={"X-Staff-Id": ids["officer"]}).json() == []


def test_calibrate_endpoint_rejects_bad_data_and_wrong_roles(api):
    client, ids = api
    bad = client.post(
        "/api/thresholds/calibrate",
        json={"source": "r", "csv": "score,label\n0.5,1\n"},
        headers={"X-Staff-Id": ids["officer"]},
    )
    assert bad.status_code == 422 and "both confirmed positive and confirmed negative" in bad.json()["detail"]
    denied = client.post(
        "/api/thresholds/calibrate",
        json={"source": "r", "csv": "score,label\n0.5,1\n0.1,0\n"},
        headers={"X-Staff-Id": ids["worker"]},
    )
    assert denied.status_code == 403
