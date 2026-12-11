"""HTTP API (FastAPI), served under /api.

Who is acting always comes from authentication, never from the request body:
- AWS ("jwt" mode): API Gateway verifies the Cognito access token and the
  ``username`` claim is matched to Staff.login. Requests that did not pass
  through the authorizer have no claims and are rejected.
- Local development ("dev" mode): the browser sends ``X-Staff-Id``. Never
  run dev mode anywhere reachable by others.

Every query is limited to the signed-in staff member's own site.
"""

import logging
import secrets
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import Engine, or_, select
from sqlalchemy.orm import Session

from followthrough import __version__, calibration, messages
from followthrough import services as svc
from followthrough.config import Settings
from followthrough.config import settings as default_settings
from followthrough.db import DEFAULT_DATABASE_URL, make_engine, make_iam_engine, make_session_factory
from followthrough.models import (
    AIResult,
    Case,
    ClinicianRead,
    Event,
    Message,
    Person,
    Site,
    Staff,
    Study,
    ThresholdVersion,
    utcnow,
)
from followthrough.storage import ALLOWED_TYPES, MAX_UPLOAD_BYTES, LocalStorage, Storage, make_storage
from followthrough.workflow import CLINICIAN_ACTIONS, CaseState, InvalidTransition, Role, allowed_actions

log = logging.getLogger(__name__)

_ERROR_STATUS = {
    svc.NotFound: 404,
    svc.PermissionDenied: 403,
    svc.Conflict: 409,
    InvalidTransition: 409,
    svc.ValidationError: 422,
}
_EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg"}


# --- request bodies ---------------------------------------------------------


class StaffIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    role: str
    login: str | None = Field(default=None, max_length=128)
    supervisor_id: int | None = None


class ThresholdIn(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    base: float = Field(ge=0, le=1)
    age_60_plus: float | None = Field(default=None, ge=0, le=1)
    prior_tb: float | None = Field(default=None, ge=0, le=1)
    note: str | None = Field(default=None, max_length=2000)


class CalibrationIn(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    csv: str = Field(min_length=1, max_length=5_000_000)
    min_sensitivity: float = Field(default=calibration.WHO_MIN_SENSITIVITY, ge=0.5, lt=1)


class PersonIn(BaseModel):
    external_ref: str = Field(min_length=1, max_length=100)
    display_name: str = Field(min_length=1, max_length=200)
    age_years: int | None = Field(default=None, ge=0, le=130)
    sex: str | None = Field(default=None, max_length=20)
    prior_tb: bool = False
    phone: str | None = Field(default=None, max_length=30)
    consent_contact: bool = False
    preferred_language: str = Field(default="en", max_length=10)


class StudyIn(BaseModel):
    person_id: int
    view: str = Field(min_length=1, max_length=10)


class UploadIn(BaseModel):
    content_type: str = Field(max_length=100)


class AIResultIn(BaseModel):
    source: str = Field(min_length=1, max_length=100)
    model_version: str = Field(min_length=1, max_length=100)
    score: float | None = Field(default=None, ge=0, le=1)
    quality_ok: bool
    heatmap_uri: str | None = Field(default=None, max_length=500)


class ReadIn(BaseModel):
    decision: str = Field(max_length=20)
    ai_shown_first: bool
    reason: str | None = Field(default=None, max_length=2000)


class AssignIn(BaseModel):
    assignee_id: int


class ActionIn(BaseModel):
    action: str = Field(max_length=40)
    note: str | None = Field(default=None, max_length=2000)


class MessageIn(BaseModel):
    template_id: str = Field(max_length=60)
    channel: str = Field(default="sms", max_length=20)
    fields: dict[str, Annotated[str, Field(max_length=200)]] = Field(default_factory=dict, max_length=20)


# --- serialisers ------------------------------------------------------------


def _dt(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value else None


def staff_out(staff: Staff) -> dict[str, Any]:
    return {
        "id": staff.id,
        "name": staff.name,
        "role": staff.role,
        "site_id": staff.site_id,
        "login": staff.login,
        "supervisor_id": staff.supervisor_id,
        "active": staff.active,
    }


def case_summary(case: Case) -> dict[str, Any]:
    return {
        "id": case.id,
        "study_id": case.study_id,
        "person_id": case.person_id,
        "person_name": case.person.display_name,
        "person_ref": case.person.external_ref,
        "site_id": case.site_id,
        "state": case.state,
        "outcome": case.outcome,
        "owner_role": case.owner_role,
        "assignee_id": case.assignee_id,
        "due_at": _dt(case.due_at),
        "escalation_level": case.escalation_level,
        "lost_from": case.lost_from,
        "allowed_actions": [a.value for a in allowed_actions(CaseState(case.state))],
        "created_at": _dt(case.created_at),
        "closed_at": _dt(case.closed_at),
    }


def case_detail(s: Session, case: Case, storage: Storage) -> dict[str, Any]:
    ai = s.scalars(select(AIResult).where(AIResult.study_id == case.study_id)).first()
    reads = s.scalars(select(ClinicianRead).where(ClinicianRead.case_id == case.id).order_by(ClinicianRead.id)).all()
    events = s.scalars(select(Event).where(Event.case_id == case.id).order_by(Event.id)).all()
    msgs = s.scalars(select(Message).where(Message.case_id == case.id).order_by(Message.id)).all()
    person, study = case.person, case.study
    return {
        **case_summary(case),
        "person": {
            "id": person.id,
            "external_ref": person.external_ref,
            "display_name": person.display_name,
            "age_years": person.age_years,
            "sex": person.sex,
            "prior_tb": person.prior_tb,
            "consent_contact": person.consent_contact,
            "has_phone": bool(person.phone),
            "preferred_language": person.preferred_language,
        },
        "study": {
            "id": study.id,
            "view": study.view,
            "captured_at": _dt(study.captured_at),
            "image_url": storage.view_url(study.image_uri) if study.image_uri else None,
        },
        "ai_result": None
        if ai is None
        else {
            "source": ai.source,
            "model_version": ai.model_version,
            "score": ai.score,
            "quality_ok": ai.quality_ok,
            "heatmap_url": storage.view_url(ai.heatmap_uri) if ai.heatmap_uri else None,
            "threshold_version_id": ai.threshold_version_id,
            "threshold_used": ai.threshold_used,
            "threshold_rules": ai.threshold_rules,
            "warnings": ai.warnings,
            "details": ai.details,
        },
        "reads": [
            {
                "reader_id": r.reader_id,
                "decision": r.decision,
                "reason": r.reason,
                "ai_shown_first": r.ai_shown_first,
                "created_at": _dt(r.created_at),
            }
            for r in reads
        ],
        "messages": [
            {"id": m.id, "channel": m.channel, "status": m.status, "body": m.body, "created_at": _dt(m.created_at)}
            for m in msgs
        ],
        "events": [
            {
                "kind": e.kind,
                "actor_id": e.actor_id,
                "from_state": e.from_state,
                "to_state": e.to_state,
                "detail": e.detail,
                "created_at": _dt(e.created_at),
            }
            for e in events
        ],
    }


def study_out(study: Study, case_id: int | None) -> dict[str, Any]:
    return {
        "id": study.id,
        "person_id": study.person_id,
        "view": study.view,
        "status": study.status,
        "error": study.error,
        "case_id": case_id,
        "captured_at": _dt(study.captured_at),
    }


# --- app --------------------------------------------------------------------


def build_engine(cfg: Settings) -> Engine:
    if cfg.db_host is not None:
        return make_iam_engine(host=cfg.db_host, database=cfg.db_name, user=cfg.db_user, region=cfg.region)
    return make_engine(cfg.database_url or DEFAULT_DATABASE_URL)


def create_app(cfg: Settings | None = None, *, engine: Engine | None = None, reader: Any = None) -> FastAPI:
    cfg = cfg or default_settings()
    engine = engine or build_engine(cfg)
    session_factory = make_session_factory(engine)
    storage = make_storage(cfg.storage, cfg.region)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    app = FastAPI(
        title="Followthrough",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.session_factory = session_factory
    app.state.engine = engine
    app.state.storage = storage
    app.state.settings = cfg
    app.state.reader = reader

    def get_session() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def current_staff(request: Request, s: Annotated[Session, Depends(get_session)]) -> Staff:
        if cfg.auth_mode == "dev":
            raw = request.headers.get("x-staff-id", "")
            if not raw.isdigit():
                raise HTTPException(401, "sign in required (dev mode: send X-Staff-Id)")
            staff = s.get(Staff, int(raw))
        else:
            event = request.scope.get("aws.event") or {}
            claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
            username = claims.get("username") or claims.get("cognito:username")
            if not username:
                raise HTTPException(401, "sign in required")
            staff = svc.staff_by_login(s, username)
        if staff is None or not staff.active:
            raise HTTPException(403, "your account is not registered as active staff")
        return staff

    def require_role(staff: Staff, *roles: Role) -> None:
        if Role(staff.role) not in roles:
            raise svc.PermissionDenied(f"needs one of: {', '.join(r.value for r in roles)}")

    for exc_type, status in _ERROR_STATUS.items():

        def handler(_request: Request, exc: Exception, _status: int = status) -> JSONResponse:
            return JSONResponse(status_code=_status, content={"detail": str(exc)})

        app.add_exception_handler(exc_type, handler)

    @app.middleware("http")
    async def request_log(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """One structured log line per request, with no request body or patient data."""
        event = request.scope.get("aws.event") or {}
        request_id = event.get("requestContext", {}).get("requestId") or uuid.uuid4().hex
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            route = request.scope.get("route")
            log.info(
                "request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "route": getattr(route, "path", request.url.path),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )

    api = APIRouter(prefix="/api")
    Me = Annotated[Staff, Depends(current_staff)]
    Db = Annotated[Session, Depends(get_session)]

    @api.get("/health")
    def health() -> dict:
        return {"ok": True}

    @api.get("/me")
    def me(staff: Me, s: Db) -> dict:
        site = s.get(Site, staff.site_id)
        return {**staff_out(staff), "site_name": site.name if site else None}

    # ---- staff and thresholds (site set-up) ----

    @api.get("/staff")
    def list_staff(staff: Me, s: Db) -> list[dict]:
        rows = s.scalars(select(Staff).where(Staff.site_id == staff.site_id).order_by(Staff.id)).all()
        return [staff_out(r) for r in rows]

    @api.post("/staff", status_code=201)
    def add_staff(body: StaffIn, staff: Me, s: Db) -> dict:
        require_role(staff, Role.PROGRAMME_OFFICER, Role.SUPERVISOR)
        if body.role in {r.value for r in svc.OVERSIGHT_ROLES} and Role(staff.role) is not Role.PROGRAMME_OFFICER:
            # Otherwise a supervisor could create an account more powerful than their own.
            raise svc.PermissionDenied("only a programme officer can add supervisors or programme officers")
        return staff_out(svc.create_staff(s, site_id=staff.site_id, **body.model_dump()))

    @api.get("/thresholds")
    def list_thresholds(staff: Me, s: Db) -> list[dict]:
        rows = s.scalars(
            select(ThresholdVersion)
            .where(ThresholdVersion.site_id == staff.site_id)
            .order_by(ThresholdVersion.created_at.desc(), ThresholdVersion.id.desc())
        ).all()
        seen: set[str] = set()
        out = []
        for v in rows:
            out.append(
                {
                    "id": v.id,
                    "source": v.source,
                    "base": v.base,
                    "age_60_plus": v.age_60_plus,
                    "prior_tb": v.prior_tb,
                    "note": v.note,
                    "set_by_id": v.set_by_id,
                    "created_at": _dt(v.created_at),
                    "in_force": v.source not in seen,
                }
            )
            seen.add(v.source)
        return out

    @api.post("/thresholds/calibrate")
    def calibrate_threshold(body: CalibrationIn, staff: Me) -> dict:
        """Analyse local validation data. Nothing is saved; the officer reviews and saves a version."""
        require_role(staff, Role.DOCTOR, Role.SUPERVISOR, Role.PROGRAMME_OFFICER)
        try:
            rows = calibration.parse_csv(body.csv)
            report = calibration.calibrate(rows, min_sensitivity=body.min_sensitivity)
            rule = calibration.suggested_rule(report)
        except calibration.CalibrationError as exc:
            raise svc.ValidationError(str(exc)) from None
        chosen = report["all"]["recommended"]
        sens_lo, sens_hi = chosen["sensitivity_ci"]
        spec_lo, spec_hi = chosen["specificity_ci"]
        note = (
            f"Calibrated on {report['all']['n']} people ({report['all']['positives']} confirmed positive), "
            f"{utcnow():%Y-%m-%d}: sensitivity {chosen['sensitivity']:.0%} (95% CI {sens_lo:.0%}-{sens_hi:.0%}), "
            f"specificity {chosen['specificity']:.0%} (95% CI {spec_lo:.0%}-{spec_hi:.0%}) at {chosen['threshold']}."
        )
        return {"source": body.source, **report, "suggested": {**rule, "note": note}}

    @api.post("/thresholds", status_code=201)
    def set_threshold(body: ThresholdIn, staff: Me, s: Db) -> dict:
        version = svc.set_threshold(s, site_id=staff.site_id, set_by_id=staff.id, **body.model_dump())
        return {"id": version.id, "source": version.source, "base": version.base}

    # ---- people, studies, uploads ----

    @api.get("/persons")
    def search_persons(staff: Me, s: Db, q: str = "") -> list[dict]:
        query = select(Person).where(Person.site_id == staff.site_id)
        if q.strip():
            like = f"%{q.strip()}%"
            query = query.where(or_(Person.external_ref.ilike(like), Person.display_name.ilike(like)))
        rows = s.scalars(query.order_by(Person.id.desc()).limit(25)).all()
        return [
            {"id": p.id, "external_ref": p.external_ref, "display_name": p.display_name, "age_years": p.age_years}
            for p in rows
        ]

    @api.post("/persons", status_code=201)
    def register_person(body: PersonIn, staff: Me, s: Db) -> dict:
        require_role(staff, Role.RADIOGRAPHER, Role.DOCTOR, Role.HEALTH_WORKER, Role.SUPERVISOR)
        person = svc.register_person(s, site_id=staff.site_id, **body.model_dump())
        return {"id": person.id, "external_ref": person.external_ref, "display_name": person.display_name}

    def _study_for(s: Session, staff: Staff, study_id: int) -> Study:
        study = svc.get(s, Study, study_id)
        if study.site_id != staff.site_id:
            raise svc.NotFound(f"Study {study_id} not found")
        return study

    @api.post("/studies", status_code=201)
    def register_study(body: StudyIn, staff: Me, s: Db) -> dict:
        require_role(staff, Role.RADIOGRAPHER, Role.DOCTOR)
        person = svc.get(s, Person, body.person_id)
        if person.site_id != staff.site_id:
            raise svc.NotFound(f"Person {body.person_id} not found")
        return study_out(svc.register_study(s, person_id=person.id, view=body.view), None)

    @api.get("/studies/{study_id}")
    def get_study(study_id: int, staff: Me, s: Db) -> dict:
        study = _study_for(s, staff, study_id)
        case_id = s.scalar(select(Case.id).where(Case.study_id == study.id))
        return study_out(study, case_id)

    @api.post("/studies/{study_id}/upload")
    def start_upload(study_id: int, body: UploadIn, staff: Me, s: Db) -> dict:
        require_role(staff, Role.RADIOGRAPHER, Role.DOCTOR)
        if body.content_type not in ALLOWED_TYPES:
            raise svc.ValidationError("upload a PNG or JPEG image")
        _study_for(s, staff, study_id)
        study = svc.begin_upload(
            s, study_id=study_id, extension=_EXTENSIONS[body.content_type], token=secrets.token_urlsafe(12)
        )
        if study.image_uri is None:  # pragma: no cover - begin_upload always sets it
            raise svc.ValidationError("upload could not be started")
        return {
            "key": study.image_uri,
            "max_bytes": MAX_UPLOAD_BYTES,
            **storage.upload_form(study.image_uri, body.content_type),
        }

    @api.post("/studies/{study_id}/ai-results", status_code=201)
    def ingest(study_id: int, body: AIResultIn, staff: Me, s: Db) -> dict:
        """For partner AI readers that return a score instead of using the built-in reader."""
        require_role(staff, Role.PROGRAMME_OFFICER)
        _study_for(s, staff, study_id)
        return case_summary(svc.ingest_ai_result(s, study_id=study_id, **body.model_dump()))

    # ---- cases ----

    @api.get("/cases")
    def list_cases(staff: Me, s: Db, state: str | None = None) -> list[dict]:
        query = select(Case).where(Case.site_id == staff.site_id)
        if state:
            query = query.where(Case.state == state)
        return [case_summary(c) for c in s.scalars(query.order_by(Case.id.desc()).limit(500)).all()]

    @api.get("/tasks")
    def tasks(staff: Me, s: Db) -> list[dict]:
        return [case_summary(c) for c in svc.tasks_for(s, staff_id=staff.id)]

    @api.get("/cases/{case_id}")
    def get_case(case_id: int, staff: Me, s: Db) -> dict:
        case = svc.case_for(s, staff, case_id)
        detail = case_detail(s, case, storage)
        detail["actions_for_me"] = [
            a.value
            for a in allowed_actions(CaseState(case.state))
            if a not in CLINICIAN_ACTIONS and (case.owner_role == staff.role or Role(staff.role) in svc.OVERSIGHT_ROLES)
        ]
        detail["can_read"] = case.state == CaseState.FLAGGED.value and staff.role == Role.DOCTOR.value
        return detail

    @api.post("/cases/{case_id}/read")
    def record_read(case_id: int, body: ReadIn, staff: Me, s: Db) -> dict:
        svc.case_for(s, staff, case_id)
        return case_summary(svc.record_read(s, case_id=case_id, reader_id=staff.id, **body.model_dump()))

    @api.post("/cases/{case_id}/assign")
    def assign(case_id: int, body: AssignIn, staff: Me, s: Db) -> dict:
        case = svc.case_for(s, staff, case_id)
        if (
            body.assignee_id != staff.id
            and Role(staff.role) not in svc.OVERSIGHT_ROLES
            and case.owner_role != staff.role
        ):
            raise svc.PermissionDenied("you can only take cases waiting on your role")
        return case_summary(svc.assign(s, case_id=case_id, assignee_id=body.assignee_id, actor_id=staff.id))

    @api.post("/cases/{case_id}/actions")
    def act(case_id: int, body: ActionIn, staff: Me, s: Db) -> dict:
        svc.case_for(s, staff, case_id)
        return case_summary(svc.apply_action(s, case_id=case_id, actor_id=staff.id, **body.model_dump()))

    @api.get("/message-templates")
    def templates(staff: Me) -> list[dict]:
        return [
            {"id": t, "fields": sorted(messages.template_fields(t) - {"name"}), "text": messages.TEMPLATES[t]}
            for t in sorted(messages.TEMPLATES)
        ]

    @api.post("/cases/{case_id}/messages", status_code=201)
    def queue_message(case_id: int, body: MessageIn, staff: Me, s: Db) -> dict:
        svc.case_for(s, staff, case_id)
        message = svc.queue_message(s, case_id=case_id, actor_id=staff.id, **body.model_dump())
        return {"id": message.id, "channel": message.channel, "body": message.body, "status": message.status}

    @api.get("/funnel")
    def site_funnel(staff: Me, s: Db) -> dict:
        return svc.funnel(s, site_id=staff.site_id)

    @api.post("/jobs/escalate")
    def run_escalation(staff: Me, s: Db) -> dict:
        require_role(staff, Role.PROGRAMME_OFFICER)
        return {"changed": svc.escalate_overdue(s)}

    # ---- local development only ----

    if cfg.auth_mode == "dev":

        @api.get("/dev/staff")
        def dev_staff(s: Db) -> list[dict]:
            return [staff_out(r) for r in s.scalars(select(Staff).order_by(Staff.site_id, Staff.id)).all()]

    if isinstance(storage, LocalStorage):

        @api.post("/local-upload", status_code=204)
        def local_upload(
            staff: Me,
            s: Db,
            key: Annotated[str, Form()],
            content_type: Annotated[str, Form(alias="Content-Type")],
            file: Annotated[UploadFile, File()],
        ) -> Response:
            from followthrough.pipeline import parse_upload_key

            if content_type not in ALLOWED_TYPES:
                raise svc.ValidationError("upload a PNG or JPEG image")
            data = file.file.read(MAX_UPLOAD_BYTES + 1)
            if len(data) > MAX_UPLOAD_BYTES:
                raise svc.ValidationError("file too large")
            try:
                _, study_id, _ = parse_upload_key(key)
            except ValueError:
                raise svc.ValidationError("not an upload key") from None
            if _study_for(s, staff, study_id).image_uri != key:
                raise svc.Conflict("upload key does not match the study")
            s.commit()  # end this request's read before the reader writes in its own session
            storage.put(key, data, content_type)
            process_upload(app, key)
            return Response(status_code=204)

        @api.get("/local-files/{key:path}")
        def local_file(key: str) -> Response:
            media = "image/png" if key.endswith(".png") else "image/jpeg"
            try:
                return Response(storage.get(key), media_type=media)
            except (FileNotFoundError, ValueError):
                raise HTTPException(404, "not found") from None

    app.include_router(api)

    if cfg.frontend_dir:
        app.mount("/", StaticFiles(directory=cfg.frontend_dir, html=True), name="frontend")

    return app


def get_reader(app: FastAPI) -> Any:
    if app.state.reader is None and app.state.settings.model_dir:
        from followthrough.reader import Reader

        app.state.reader = Reader(app.state.settings.model_dir)
    return app.state.reader


def process_upload(app: FastAPI, image_key: str) -> None:
    """Local stand-in for the S3-triggered reader Lambda."""
    from followthrough.pipeline import parse_upload_key, read_and_store

    _, study_id, _ = parse_upload_key(image_key)
    with app.state.session_factory() as s:
        reader = get_reader(app)
        if reader is None:
            svc.mark_study_failed(s, study_id=study_id, error="No AI reader configured (run tools/export_model.py).")
        else:
            try:
                study_id, summary, heatmap_key = read_and_store(reader, app.state.storage, image_key)
                svc.record_reader_output(
                    s, study_id=study_id, image_key=image_key, summary=summary, heatmap_key=heatmap_key
                )
            except Exception as exc:  # report any reader failure on the study
                log.exception("reader failed for %s", image_key.replace("\r", "").replace("\n", ""))
                svc.mark_study_failed(s, study_id=study_id, error=f"Reader failed: {exc}")
        s.commit()


def __getattr__(name: str) -> Any:
    # ``uvicorn followthrough.api:app`` builds the app lazily, so importing this
    # module (for example in tests) does not create a database file.
    if name == "app":
        return create_app()
    raise AttributeError(name)
