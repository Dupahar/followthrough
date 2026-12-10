"""Load synthetic demo data. All people and scores are made up.

Usage:  python -m followthrough.demo [database-url]
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta

from sqlalchemy.orm import Session, sessionmaker

from followthrough import services as svc
from followthrough.db import DEFAULT_DATABASE_URL, make_engine, make_session_factory
from followthrough.models import Case, Staff, utcnow

SITE_NAME = "Demo Diagnostic Centre"
SOURCE = "demo-reader"
# The built-in reader (see reader.py). Its threshold is the model's own
# operating point, NOT a calibrated TB threshold.
XRV_SOURCE = "xrv-densenet121-res224-all"

DEMO_STAFF = (
    ("officer", "Officer Rao (demo)", "programme_officer"),
    ("supervisor", "Supervisor Iyer (demo)", "supervisor"),
    ("doctor", "Dr Mehta (demo)", "doctor"),
    ("worker", "Worker Das (demo)", "health_worker"),
    ("radiographer", "Radiographer Khan (demo)", "radiographer"),
)


def seed_session(
    s: Session, *, logins: dict[str, str] | None = None, people: int = 40, rng_seed: int = 7
) -> dict[str, int]:
    """Create the demo site in an open session (the caller commits).

    ``logins`` maps a demo staff key (officer, supervisor, doctor, worker,
    radiographer) to a sign-in username.
    """
    logins = logins or {}
    rng = random.Random(rng_seed)
    start = utcnow() - timedelta(days=6)
    site = svc.create_site(s, name=SITE_NAME, district="Demo District")
    staff: dict[str, Staff] = {}
    for key, name, role in DEMO_STAFF:
        supervisor_id = staff["supervisor"].id if key == "worker" else None
        staff[key] = svc.create_staff(
            s, site_id=site.id, name=name, role=role, login=logins.get(key), supervisor_id=supervisor_id
        )
    officer, doctor, worker = staff["officer"], staff["doctor"], staff["worker"]
    svc.set_threshold(
        s,
        site_id=site.id,
        source=SOURCE,
        base=0.60,
        age_60_plus=0.45,
        prior_tb=0.45,
        set_by_id=officer.id,
        note="Placeholder values for the demo; a real site calibrates on its own data.",
        now=start,
    )
    svc.set_threshold(
        s,
        site_id=site.id,
        source=XRV_SOURCE,
        base=0.50,
        age_60_plus=0.45,
        prior_tb=0.45,
        set_by_id=officer.id,
        note="0.5 is the model's own operating point. Not calibrated, and the model is not TB-validated.",
        now=start,
    )

    counter = iter(range(1, 100_000))

    def screen(when: datetime, high_share: float) -> Case:
        n = next(counter)
        person = svc.register_person(
            s,
            site_id=site.id,
            external_ref=f"DEMO-{n:04d}",
            display_name=f"Demo Person {n}",
            age_years=rng.randint(8, 80),
            prior_tb=rng.random() < 0.1,
            phone="+10000000000",
            consent_contact=rng.random() < 0.8,
        )
        study = svc.register_study(s, person_id=person.id, view="AP" if rng.random() < 0.1 else "PA", captured_at=when)
        quality_ok = rng.random() > 0.05
        # A screening camp's mix: mostly low scores, some high.
        score = rng.betavariate(5, 2) if rng.random() < high_share else rng.betavariate(2, 5)
        return svc.ingest_ai_result(
            s,
            study_id=study.id,
            source=SOURCE,
            model_version="0.0-demo",
            score=round(score, 3) if quality_ok else None,
            quality_ok=quality_ok,
            now=when,
        )

    for i in range(people):
        when = start + timedelta(hours=3 * i)
        case = screen(when, high_share=0.35)
        if case.state != "flagged" or rng.random() < 0.3:
            continue  # leave some flagged cases waiting for the doctor
        agree = rng.random() < 0.8
        svc.record_read(
            s,
            case_id=case.id,
            reader_id=doctor.id,
            decision="agree" if agree else "disagree",
            reason=None if agree else "Old healed scarring; no active change.",
            ai_shown_first=rng.random() < 0.5,
            now=when + timedelta(hours=4),
        )
        if not agree:
            continue
        svc.assign(s, case_id=case.id, assignee_id=worker.id, now=when + timedelta(hours=5))
        # Each later step happens for some people and not others, which is the point.
        steps = [("sample_collected", 0.7, 30), ("result_positive", 0.4, 60), ("treatment_started", 0.7, 90)]
        for action, chance, after in steps:
            if rng.random() >= chance:
                break
            if action == "result_positive" and rng.random() < 0.5:
                svc.apply_action(
                    s, case_id=case.id, action="result_negative", actor_id=worker.id, now=when + timedelta(hours=after)
                )
                break
            svc.apply_action(s, case_id=case.id, action=action, actor_id=worker.id, now=when + timedelta(hours=after))
    # Run the deadline job as if it had been running daily, so some cases are escalated or lost.
    for day in range(1, 7):
        svc.escalate_overdue(s, now=start + timedelta(days=day))
    svc.escalate_overdue(s)
    # This morning's screenings, still waiting for the doctor.
    for k in range(8):
        screen(utcnow() - timedelta(hours=8 - k), high_share=0.6)
    return {"site_id": site.id, **{f"{key}_id": member.id for key, member in staff.items()}}


def seed(
    session_factory: sessionmaker[Session], *, logins: dict[str, str] | None = None, people: int = 40
) -> dict[str, int]:
    with session_factory() as s:
        ids = seed_session(s, logins=logins, people=people)
        s.commit()
        return ids


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_DATABASE_URL
    engine = make_engine(url)
    ids = seed(make_session_factory(engine))
    engine.dispose()
    print(f"Loaded demo data into {url}: {ids}")
    print("Start the app with:  uvicorn followthrough.api:app --reload   then open http://127.0.0.1:8000/")


if __name__ == "__main__":
    main()
