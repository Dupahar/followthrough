"""Application services: every change to a case goes through here.

Functions take a SQLAlchemy session and flush but do not commit; the caller
(an API request or a job) owns the transaction. Every state change writes an
Event row so the full history of a case can be reconstructed.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from followthrough import messages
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
from followthrough.triage import PersonFactors, ThresholdRule, TriageError, triage
from followthrough.workflow import (
    CLINICIAN_ACTIONS,
    OPEN_STATES,
    OWNER_ROLE,
    Action,
    CaseState,
    DeadlinePolicy,
    InvalidTransition,
    Outcome,
    Role,
    escalate,
    next_state,
)

DEFAULT_POLICY = DeadlinePolicy()
VIEWS = frozenset({"PA", "AP", "LATERAL"})
LANGUAGES = frozenset({"en", "hi"})
# Roles that may act on any case at their own site, whoever owns it.
OVERSIGHT_ROLES = frozenset({Role.SUPERVISOR, Role.PROGRAMME_OFFICER})


class ServiceError(Exception):
    pass


class NotFound(ServiceError):
    pass


class Conflict(ServiceError):
    pass


class ValidationError(ServiceError):
    pass


class PermissionDenied(ServiceError):
    pass


T = TypeVar("T")


def get(s: Session, model: type[T], obj_id: int) -> T:
    obj = s.get(model, obj_id)
    if obj is None:
        raise NotFound(f"{model.__name__} {obj_id} not found")
    return obj


def _log(
    s: Session,
    *,
    kind: str,
    case: Case | None = None,
    actor_id: int | None = None,
    from_state: str | None = None,
    to_state: str | None = None,
    now: datetime,
    **detail: Any,
) -> None:
    s.add(
        Event(
            case_id=case.id if case else None,
            actor_id=actor_id,
            kind=kind,
            from_state=from_state,
            to_state=to_state,
            detail=detail,
            created_at=now,
        )
    )


# --- set-up -----------------------------------------------------------------


def create_site(s: Session, *, name: str, district: str | None = None) -> Site:
    site = Site(name=name, district=district)
    s.add(site)
    s.flush()
    return site


def create_staff(
    s: Session,
    *,
    site_id: int,
    name: str,
    role: str,
    supervisor_id: int | None = None,
    login: str | None = None,
) -> Staff:
    get(s, Site, site_id)
    name = name.strip()
    if not name:
        raise ValidationError("name must not be blank")
    try:
        role = Role(role)
    except ValueError:
        raise ValidationError(f"unknown role {role!r}") from None
    if supervisor_id is not None:
        supervisor = get(s, Staff, supervisor_id)
        if supervisor.site_id != site_id:
            raise ValidationError("supervisor must work at the same site")
    if login is not None:
        login = login.strip().lower()
        if not login:
            raise ValidationError("login must not be blank")
        if staff_by_login(s, login) is not None:
            raise Conflict(f"login {login!r} is already in use")
    staff = Staff(site_id=site_id, name=name, role=role.value, supervisor_id=supervisor_id, login=login)
    s.add(staff)
    s.flush()
    return staff


def staff_by_login(s: Session, login: str) -> Staff | None:
    return s.scalars(select(Staff).where(Staff.login == login.strip().lower())).first()


def case_for(s: Session, staff: Staff, case_id: int) -> Case:
    """Fetch a case the staff member may see (same site only)."""
    case = get(s, Case, case_id)
    if case.site_id != staff.site_id:
        raise NotFound(f"Case {case_id} not found")  # don't reveal other sites' cases
    return case


def set_threshold(
    s: Session,
    *,
    site_id: int,
    source: str,
    base: float,
    age_60_plus: float | None = None,
    prior_tb: float | None = None,
    set_by_id: int | None = None,
    note: str | None = None,
    now: datetime | None = None,
) -> ThresholdVersion:
    now = now or utcnow()
    get(s, Site, site_id)
    if set_by_id is not None:
        setter = get(s, Staff, set_by_id)
        if setter.site_id != site_id or Role(setter.role) not in OVERSIGHT_ROLES | {Role.DOCTOR}:
            raise PermissionDenied("only a doctor, supervisor or programme officer at the site can set thresholds")
    try:
        ThresholdRule(base, age_60_plus, prior_tb)
    except TriageError as exc:
        raise ValidationError(str(exc)) from None
    version = ThresholdVersion(
        site_id=site_id,
        source=source,
        base=base,
        age_60_plus=age_60_plus,
        prior_tb=prior_tb,
        set_by_id=set_by_id,
        note=note,
        created_at=now,
    )
    s.add(version)
    s.flush()
    _log(
        s,
        kind="threshold_set",
        actor_id=set_by_id,
        now=now,
        site_id=site_id,
        source=source,
        threshold_version_id=version.id,
        base=base,
        age_60_plus=age_60_plus,
        prior_tb=prior_tb,
    )
    return version


def current_threshold(s: Session, site_id: int, source: str) -> ThresholdVersion | None:
    return s.scalars(
        select(ThresholdVersion)
        .where(ThresholdVersion.site_id == site_id, ThresholdVersion.source == source)
        .order_by(ThresholdVersion.created_at.desc(), ThresholdVersion.id.desc())
        .limit(1)
    ).first()


def register_person(
    s: Session,
    *,
    site_id: int,
    external_ref: str,
    display_name: str,
    age_years: int | None = None,
    sex: str | None = None,
    prior_tb: bool = False,
    phone: str | None = None,
    consent_contact: bool = False,
    preferred_language: str = "en",
) -> Person:
    get(s, Site, site_id)
    external_ref, display_name = external_ref.strip(), display_name.strip()
    if not external_ref or not display_name:
        raise ValidationError("the person's ID and name must not be blank")
    if age_years is not None and not 0 <= age_years <= 130:
        raise ValidationError("age_years must be between 0 and 130")
    if preferred_language not in LANGUAGES:
        raise ValidationError(f"preferred_language must be one of {sorted(LANGUAGES)}")
    existing = s.scalars(select(Person).where(Person.site_id == site_id, Person.external_ref == external_ref)).first()
    if existing is not None:
        raise Conflict(f"person {external_ref!r} is already registered at this site")
    person = Person(
        site_id=site_id,
        external_ref=external_ref,
        display_name=display_name,
        age_years=age_years,
        sex=sex,
        prior_tb=prior_tb,
        phone=phone,
        consent_contact=consent_contact,
        preferred_language=preferred_language,
    )
    s.add(person)
    s.flush()
    return person


def register_study(
    s: Session,
    *,
    person_id: int,
    view: str,
    image_uri: str | None = None,
    captured_at: datetime | None = None,
) -> Study:
    person = get(s, Person, person_id)
    view = view.upper()
    if view not in VIEWS:
        raise ValidationError(f"view must be one of {sorted(VIEWS)}")
    study = Study(
        person_id=person.id,
        site_id=person.site_id,
        view=view,
        image_uri=image_uri,
        captured_at=captured_at or utcnow(),
    )
    s.add(study)
    s.flush()
    return study


# --- AI result and triage ---------------------------------------------------


def ingest_ai_result(
    s: Session,
    *,
    study_id: int,
    source: str,
    model_version: str,
    score: float | None,
    quality_ok: bool,
    heatmap_uri: str | None = None,
    details: dict[str, Any] | None = None,
    now: datetime | None = None,
    policy: DeadlinePolicy = DEFAULT_POLICY,
) -> Case:
    """Record an AI reader's output for a study and open its case."""
    now = now or utcnow()
    study = get(s, Study, study_id)
    if s.scalars(select(AIResult).where(AIResult.study_id == study_id)).first() is not None:
        raise Conflict(f"study {study_id} already has an AI result")
    if heatmap_uri is not None and not heatmap_uri.startswith(f"heatmaps/{study.site_id}/{study.id}/"):
        # A key outside this study's folder could point at another site's image,
        # and a malformed one would break the case page when its link is signed.
        raise ValidationError("heatmap_uri must be a heatmap stored for this study")
    version = current_threshold(s, study.site_id, source)
    if version is None:
        raise ValidationError(
            f"no threshold is set for source {source!r} at this site; calibrate one before ingesting results"
        )
    person = study.person
    try:
        decision = triage(
            score=score,
            quality_ok=quality_ok,
            view=study.view,
            rule=ThresholdRule(version.base, version.age_60_plus, version.prior_tb),
            factors=PersonFactors(person.age_years, person.prior_tb),
        )
    except TriageError as exc:
        raise ValidationError(str(exc)) from None

    s.add(
        AIResult(
            study_id=study.id,
            source=source,
            model_version=model_version,
            score=score,
            quality_ok=quality_ok,
            heatmap_uri=heatmap_uri,
            threshold_version_id=version.id,
            threshold_used=decision.threshold,
            threshold_rules=list(decision.rules),
            warnings=list(decision.warnings),
            details=details or {},
            created_at=now,
        )
    )
    study.status = "read"
    study.error = None
    state = decision.state
    routine = state is CaseState.ROUTINE
    case = Case(
        study_id=study.id,
        person_id=person.id,
        site_id=study.site_id,
        state=state.value,
        outcome=Outcome.BELOW_THRESHOLD.value if routine else None,
        owner_role=OWNER_ROLE[state].value if state in OWNER_ROLE else None,
        due_at=policy.due_at(state, now),
        created_at=now,
        updated_at=now,
        closed_at=now if routine else None,
    )
    s.add(case)
    s.flush()
    _log(
        s,
        kind="case_opened",
        case=case,
        to_state=state.value,
        now=now,
        source=source,
        model_version=model_version,
        score=score,
        quality_ok=quality_ok,
        threshold_version_id=version.id,
        threshold_used=decision.threshold,
        threshold_rules=list(decision.rules),
        warnings=list(decision.warnings),
    )
    return case


def begin_upload(s: Session, *, study_id: int, extension: str, token: str) -> Study:
    """Reserve the storage key for a study's image. The server chooses the key."""
    study = get(s, Study, study_id)
    if study.status == "read":
        raise Conflict(f"study {study_id} has already been read")
    study.image_uri = f"uploads/{study.site_id}/{study.id}/{token}.{extension}"
    study.status = "uploading"
    study.error = None
    s.flush()
    return study


def record_reader_output(
    s: Session,
    *,
    study_id: int,
    image_key: str,
    summary: dict[str, Any],
    heatmap_key: str | None,
    now: datetime | None = None,
) -> Case | None:
    """Turn the reader's output for an uploaded image into a case.

    Called by the reader (a Lambda on AWS, in-process locally). If the case
    can't be opened, for example because the site has no threshold for this
    reader yet, the study is marked failed with the reason so staff can see it.
    """
    study = get(s, Study, study_id)
    if study.image_uri != image_key:
        raise Conflict(f"image {image_key!r} is not the current upload for study {study_id}")
    # S3 delivers events at least once and failed reads can be replayed, so a
    # second result for an image that already has one returns the same case.
    if s.scalars(select(AIResult).where(AIResult.study_id == study_id)).first() is not None:
        return s.scalars(select(Case).where(Case.study_id == study_id)).first()
    details = {k: summary.get(k) for k in ("top_finding", "findings", "quality_reasons") if summary.get(k) is not None}
    try:
        # ingest_ai_result validates everything before it writes, so a
        # ServiceError here leaves nothing half-written.
        return ingest_ai_result(
            s,
            study_id=study_id,
            source=summary["source"],
            model_version=summary["model_version"],
            score=summary.get("score"),
            quality_ok=bool(summary["quality_ok"]),
            heatmap_uri=heatmap_key,
            details=details,
            now=now,
        )
    except ServiceError as exc:
        mark_study_failed(s, study_id=study_id, error=str(exc))
        return None


def mark_study_failed(s: Session, *, study_id: int, error: str) -> None:
    study = get(s, Study, study_id)
    study.status = "failed"
    study.error = error[:2000]
    s.flush()


# --- case actions -----------------------------------------------------------


def _transition(
    s: Session,
    case: Case,
    action: Action,
    *,
    actor_id: int | None,
    now: datetime,
    policy: DeadlinePolicy,
    **detail: Any,
) -> Case:
    state = CaseState(case.state)
    lost_from = CaseState(case.lost_from) if case.lost_from else None
    transition = next_state(state, action, lost_from=lost_from)
    new_state = transition.to

    new_owner = OWNER_ROLE.get(new_state)
    if new_owner is None or case.owner_role != new_owner.value:
        case.assignee_id = None  # hand-off to a different role
    case.state = new_state.value
    case.owner_role = new_owner.value if new_owner else None
    case.due_at = policy.due_at(new_state, now)
    case.escalation_level = 0
    case.updated_at = now
    if state is CaseState.LOST:
        case.lost_from = None
    if transition.outcome is not None:
        case.outcome = transition.outcome.value
    if new_state is CaseState.CLOSED:
        case.closed_at = now
    s.flush()
    _log(
        s,
        kind="transition",
        case=case,
        actor_id=actor_id,
        from_state=state.value,
        to_state=new_state.value,
        now=now,
        action=action.value,
        outcome=case.outcome,
        **detail,
    )
    return case


def _staff_at_site(s: Session, staff_id: int, site_id: int) -> Staff:
    staff = get(s, Staff, staff_id)
    if staff.site_id != site_id:
        raise PermissionDenied("staff member does not work at this case's site")
    if not staff.active:
        raise PermissionDenied("staff member is inactive")
    return staff


def record_read(
    s: Session,
    *,
    case_id: int,
    reader_id: int,
    decision: str,
    ai_shown_first: bool,
    reason: str | None = None,
    now: datetime | None = None,
    policy: DeadlinePolicy = DEFAULT_POLICY,
) -> Case:
    """A doctor's own decision on a flagged case. The only way to agree or disagree."""
    now = now or utcnow()
    case = get(s, Case, case_id)
    reader = _staff_at_site(s, reader_id, case.site_id)
    if Role(reader.role) is not Role.DOCTOR:
        raise PermissionDenied("only a doctor can record a read")
    try:
        action = Action(decision)
    except ValueError:
        action = None
    if action not in CLINICIAN_ACTIONS:
        raise ValidationError("decision must be 'agree' or 'disagree'")
    if action is Action.DISAGREE and not (reason and reason.strip()):
        raise ValidationError("a reason is required when disagreeing with the AI flag")
    if CaseState(case.state) is not CaseState.FLAGGED:
        raise InvalidTransition(f"case is {case.state}, not flagged")

    read = ClinicianRead(
        case_id=case.id,
        reader_id=reader.id,
        decision=action.value,
        reason=reason,
        ai_shown_first=ai_shown_first,
        created_at=now,
    )
    s.add(read)
    s.flush()
    return _transition(
        s,
        case,
        action,
        actor_id=reader.id,
        now=now,
        policy=policy,
        read_id=read.id,
        ai_shown_first=ai_shown_first,
        reason=reason,
    )


def apply_action(
    s: Session,
    *,
    case_id: int,
    action: str,
    actor_id: int,
    note: str | None = None,
    now: datetime | None = None,
    policy: DeadlinePolicy = DEFAULT_POLICY,
) -> Case:
    now = now or utcnow()
    case = get(s, Case, case_id)
    actor = _staff_at_site(s, actor_id, case.site_id)
    try:
        act = Action(action)
    except ValueError:
        raise ValidationError(f"unknown action {action!r}") from None
    if act in CLINICIAN_ACTIONS:
        raise ValidationError("agree/disagree must be recorded as a clinician read")
    role = Role(actor.role)
    if role not in OVERSIGHT_ROLES and case.owner_role != role.value:
        raise PermissionDenied(f"a {role.value} cannot act on a case owned by {case.owner_role}")
    return _transition(s, case, act, actor_id=actor.id, now=now, policy=policy, note=note)


def assign(
    s: Session, *, case_id: int, assignee_id: int, actor_id: int | None = None, now: datetime | None = None
) -> Case:
    now = now or utcnow()
    case = get(s, Case, case_id)
    if CaseState(case.state) not in OPEN_STATES:
        raise InvalidTransition("cannot assign a finished case")
    assignee = _staff_at_site(s, assignee_id, case.site_id)
    if actor_id is not None:
        _staff_at_site(s, actor_id, case.site_id)
    if assignee.role != case.owner_role and Role(assignee.role) not in OVERSIGHT_ROLES:
        raise ValidationError(f"case needs a {case.owner_role}, not a {assignee.role}")
    previous = case.assignee_id
    case.assignee_id = assignee.id
    case.updated_at = now
    s.flush()
    _log(s, kind="assigned", case=case, actor_id=actor_id, now=now, assignee_id=assignee.id, previous=previous)
    return case


# --- deadlines --------------------------------------------------------------


def escalate_overdue(
    s: Session, *, now: datetime | None = None, policy: DeadlinePolicy = DEFAULT_POLICY
) -> list[dict[str, Any]]:
    """Escalate every case past its deadline; mark lost once escalations run out.

    Safe to run repeatedly (for example from a scheduler): a case is only
    touched when its current deadline has passed.
    """
    now = now or utcnow()
    overdue = s.scalars(
        select(Case).where(Case.due_at.is_not(None), Case.due_at < now).order_by(Case.due_at, Case.id)
    ).all()
    report: list[dict[str, Any]] = []
    for case in overdue:
        state = CaseState(case.state)
        step = escalate(state, case.escalation_level, now, policy)
        if step.mark_lost:
            case.lost_from = state.value
            case.state = CaseState.LOST.value
            case.owner_role = OWNER_ROLE[CaseState.LOST].value
            case.assignee_id = None
            case.due_at = None
            kind = "marked_lost"
        else:
            # Pass the case up to the assignee's supervisor, if there is one.
            if case.assignee_id is not None:
                assignee = s.get(Staff, case.assignee_id)
                if assignee is not None and assignee.supervisor_id is not None:
                    case.assignee_id = assignee.supervisor_id
            case.escalation_level = step.new_level
            case.due_at = step.new_due_at
            kind = "escalated"
        case.updated_at = now
        s.flush()
        _log(
            s,
            kind=kind,
            case=case,
            from_state=state.value,
            to_state=case.state,
            now=now,
            escalation_level=case.escalation_level,
            assignee_id=case.assignee_id,
        )
        report.append({"case_id": case.id, "result": kind, "state": case.state})
    return report


# --- views ------------------------------------------------------------------


def tasks_for(s: Session, *, staff_id: int) -> list[Case]:
    """Open cases this person should act on, soonest deadline first."""
    staff = get(s, Staff, staff_id)
    role = Role(staff.role)
    query = select(Case).where(Case.site_id == staff.site_id, Case.state.in_([st.value for st in OPEN_STATES]))
    if role is Role.SUPERVISOR:
        query = query.where((Case.escalation_level > 0) | (Case.assignee_id == staff.id))
    elif role is Role.PROGRAMME_OFFICER:
        query = query.where((Case.state == CaseState.LOST.value) | (Case.assignee_id == staff.id))
    else:
        query = query.where(
            Case.owner_role == role.value,
            (Case.assignee_id.is_(None)) | (Case.assignee_id == staff.id),
        )
    cases = s.scalars(query).all()
    return sorted(cases, key=lambda c: (c.due_at is None, c.due_at or datetime.max, c.id))


def funnel(s: Session, *, site_id: int, now: datetime | None = None) -> dict[str, Any]:
    """Counts at each step of the cascade, for the programme dashboard."""
    now = now or utcnow()
    get(s, Site, site_id)
    site_cases = select(Case.id).where(Case.site_id == site_id)

    def reached(state: CaseState) -> int:
        return (
            s.scalar(
                select(func.count(func.distinct(Event.case_id))).where(
                    Event.case_id.in_(site_cases), Event.to_state == state.value
                )
            )
            or 0
        )

    by_state = dict(
        s.execute(select(Case.state, func.count()).where(Case.site_id == site_id).group_by(Case.state)).all()
    )
    by_outcome = dict(
        s.execute(
            select(Case.outcome, func.count())
            .where(Case.site_id == site_id, Case.outcome.is_not(None))
            .group_by(Case.outcome)
        ).all()
    )
    overdue = (
        s.scalar(select(func.count()).where(Case.site_id == site_id, Case.due_at.is_not(None), Case.due_at < now)) or 0
    )
    return {
        "screened": sum(by_state.values()),
        "reached": {
            "rejected_quality": reached(CaseState.REJECTED_QUALITY),
            "flagged": reached(CaseState.FLAGGED),
            "referred": reached(CaseState.REFERRED),
            "sample_collected": reached(CaseState.SAMPLE_COLLECTED),
            "confirmed": reached(CaseState.CONFIRMED),
            "treatment_started": by_outcome.get(Outcome.TREATMENT_STARTED.value, 0),
            "ever_lost": reached(CaseState.LOST),
        },
        "current_state": by_state,
        "outcomes": by_outcome,
        "overdue_now": overdue,
    }


def case_feed(s: Session, *, after_event_id: int = 0, limit: int = 200) -> dict[str, Any]:
    """Cases that changed since ``after_event_id``, for an outside ticketing system.

    Deliberately carries no personal data: no name, ID, age, phone, score or
    result. A ticket only needs to know that a case exists, which step it is
    at, who owns it and when it is due. ``cursor`` is the event to resume from.
    """
    limit = max(1, min(limit, 500))
    events = s.execute(
        select(Event.id, Event.case_id)
        .where(Event.id > after_event_id, Event.case_id.is_not(None))
        .order_by(Event.id)
        .limit(limit)
    ).all()
    if not events:
        return {"cases": [], "cursor": after_event_id, "more": False}
    case_ids = sorted({case_id for _, case_id in events if case_id is not None})
    cases = s.scalars(select(Case).where(Case.id.in_(case_ids)).order_by(Case.id)).all()
    sites = {site.id: site.name for site in s.scalars(select(Site)).all()}
    return {
        "cases": [
            {
                "case_id": c.id,
                "site_id": c.site_id,
                "site": sites.get(c.site_id, ""),
                "state": c.state,
                "outcome": c.outcome,
                "owner_role": c.owner_role,
                "due_at": c.due_at.isoformat() + "Z" if c.due_at else None,
                "escalation_level": c.escalation_level,
                "lost_from": c.lost_from,
                "open": CaseState(c.state) in OPEN_STATES,
            }
            for c in cases
        ],
        "cursor": events[-1][0],
        "more": len(events) == limit,
    }


# --- patient messages -------------------------------------------------------


def queue_message(
    s: Session,
    *,
    case_id: int,
    template_id: str,
    fields: dict[str, str],
    actor_id: int,
    channel: str = "sms",
    now: datetime | None = None,
) -> Message:
    """Render a neutral message and queue it. Nothing is sent from here."""
    now = now or utcnow()
    case = get(s, Case, case_id)
    _staff_at_site(s, actor_id, case.site_id)
    if CaseState(case.state) not in OPEN_STATES:
        raise InvalidTransition("cannot message about a finished case")
    person = case.person
    if not person.consent_contact:
        raise PermissionDenied("the person has not consented to be contacted")
    if not person.phone:
        raise ValidationError("the person has no phone number")
    if channel not in {"sms", "voice", "whatsapp"}:
        raise ValidationError("channel must be sms, voice or whatsapp")
    all_fields = {"name": person.display_name, **fields}
    try:
        body = messages.render(template_id, **all_fields)
    except (KeyError, ValueError) as exc:  # unknown template, missing field, or UnsafeMessage
        raise ValidationError(str(exc)) from None
    message = Message(case_id=case.id, template_id=template_id, channel=channel, body=body, created_at=now)
    s.add(message)
    s.flush()
    # The body is not copied into the audit log, to keep personal text in one place.
    _log(
        s, kind="message_queued", case=case, actor_id=actor_id, now=now, message_id=message.id, template_id=template_id
    )
    return message
