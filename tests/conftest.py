from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest

from followthrough import services as svc
from followthrough.db import make_engine, make_session_factory

T0 = datetime(2027, 1, 4, 9, 0)
SOURCE = "test-reader"


@pytest.fixture
def session():
    engine = make_engine("sqlite://")
    with make_session_factory(engine)() as s:
        yield s
    engine.dispose()


@dataclass
class World:
    site_id: int
    other_site_id: int
    officer: int
    supervisor: int
    doctor: int
    worker: int
    radiographer: int
    other_doctor: int


@pytest.fixture
def world(session) -> World:
    site = svc.create_site(session, name="Test Centre")
    other = svc.create_site(session, name="Other Centre")
    officer = svc.create_staff(session, site_id=site.id, name="PO", role="programme_officer")
    supervisor = svc.create_staff(session, site_id=site.id, name="Sup", role="supervisor")
    doctor = svc.create_staff(session, site_id=site.id, name="Doc", role="doctor")
    worker = svc.create_staff(session, site_id=site.id, name="HW", role="health_worker", supervisor_id=supervisor.id)
    radiographer = svc.create_staff(session, site_id=site.id, name="Rad", role="radiographer")
    other_doctor = svc.create_staff(session, site_id=other.id, name="Doc2", role="doctor")
    svc.set_threshold(session, site_id=site.id, source=SOURCE, base=0.6, age_60_plus=0.45, prior_tb=0.5, now=T0)
    return World(site.id, other.id, officer.id, supervisor.id, doctor.id, worker.id, radiographer.id, other_doctor.id)


_counter = iter(range(1, 10_000))


def new_case(
    session,
    world: World,
    *,
    score: float | None = 0.9,
    quality_ok: bool = True,
    age: int = 40,
    prior_tb: bool = False,
    view: str = "PA",
    consent: bool = True,
    now: datetime = T0,
):
    n = next(_counter)
    person = svc.register_person(
        session,
        site_id=world.site_id,
        external_ref=f"P{n}",
        display_name=f"Person {n}",
        age_years=age,
        prior_tb=prior_tb,
        phone="+10000000000",
        consent_contact=consent,
    )
    study = svc.register_study(session, person_id=person.id, view=view, captured_at=now)
    return svc.ingest_ai_result(
        session,
        study_id=study.id,
        source=SOURCE,
        model_version="1.0",
        score=score,
        quality_ok=quality_ok,
        now=now,
    )
