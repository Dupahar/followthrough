"""API Lambda: HTTP requests via API Gateway, plus internal jobs.

Internal jobs arrive as direct invocations (from the reader Lambda, the
escalation schedule, or the deploy scripts) with a ``followthrough_internal``
key. Only principals allowed to invoke this function can send them; API
Gateway requests never carry that key at the top level.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from followthrough import demo, migrate
from followthrough import services as svc
from followthrough.models import Site, Study
from followthrough.pipeline import parse_upload_key

if TYPE_CHECKING:
    from fastapi import FastAPI

log = logging.getLogger()
log.setLevel(logging.INFO)


@lru_cache(maxsize=1)
def _get_app() -> tuple[FastAPI, Any]:
    """Build the app once per Lambda instance (reused across invocations)."""
    from mangum import Mangum

    from followthrough.api import create_app

    app = create_app()
    return app, Mangum(app, lifespan="off")


def handler(event: dict[str, Any], context: Any) -> Any:
    app, http = _get_app()
    job = event.get("followthrough_internal") if isinstance(event, dict) else None
    if job is None:
        return http(event, context)
    log.info("internal job %s", job)
    if job == "migrate":
        return {"ok": True, "schema": migrate.upgrade(app.state.engine)}
    with app.state.session_factory() as s:
        result = _run_job(s, job, event)
        s.commit()
    return result


def _run_job(s: Session, job: str, event: dict[str, Any]) -> dict[str, Any]:
    if job == "escalate":
        return {"changed": svc.escalate_overdue(s)}

    if job == "ai_result":
        case = svc.record_reader_output(
            s,
            study_id=int(event["study_id"]),
            image_key=event["image_key"],
            summary=event["summary"],
            heatmap_key=event.get("heatmap_key"),
        )
        return {"case_id": case.id if case else None}

    if job == "case_feed":
        return svc.case_feed(s, after_event_id=int(event.get("after_event_id", 0)), limit=int(event.get("limit", 200)))

    if job == "study_failed":
        _, study_id, _ = parse_upload_key(event["image_key"])
        study = svc.get(s, Study, study_id)
        if study.image_uri == event["image_key"]:
            svc.mark_study_failed(s, study_id=study_id, error=event.get("error", "reader failed"))
        return {"study_id": study_id}

    if job == "bootstrap":
        return _bootstrap(s, event)

    if job == "seed_demo":
        existing = s.scalars(select(Site).where(Site.name == demo.SITE_NAME)).first()
        if existing is not None:
            return {"site_id": existing.id, "created": False}
        ids = demo.seed_session(s, logins=event.get("logins", {}), people=int(event.get("people", 40)))
        return {**ids, "created": True}

    raise ValueError(f"unknown internal job {job!r}")


def _bootstrap(s: Session, event: dict[str, Any]) -> dict[str, Any]:
    """Idempotently create a site, its staff (with logins) and thresholds."""
    site_in = event["site"]
    site = s.scalars(select(Site).where(Site.name == site_in["name"])).first()
    if site is None and not event.get("create_site", True):
        # Adding one staff member must not create a new, empty site from a typo.
        raise svc.NotFound(f"no site is named {site_in['name']!r}")
    if site is None:
        site = svc.create_site(s, name=site_in["name"], district=site_in.get("district"))
    created: list[str] = []
    for person in event.get("staff", []):
        if svc.staff_by_login(s, person["login"]) is None:
            supervisor = svc.staff_by_login(s, person["supervisor_login"]) if person.get("supervisor_login") else None
            svc.create_staff(
                s,
                site_id=site.id,
                name=person["name"],
                role=person["role"],
                login=person["login"],
                supervisor_id=supervisor.id if supervisor else None,
            )
            created.append(person["login"].strip().lower())
    for t in event.get("thresholds", []):
        current = svc.current_threshold(s, site.id, t["source"])
        if current is None:
            svc.set_threshold(s, site_id=site.id, **t)
    return {"site_id": site.id, "created_staff": created}
