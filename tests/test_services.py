from datetime import timedelta

import pytest
from conftest import SOURCE, T0, new_case
from sqlalchemy import select

from followthrough import services as svc
from followthrough.models import AIResult, Event
from followthrough.workflow import DEFAULT_DEADLINE_HOURS, CaseState, InvalidTransition


def hours(n):
    return timedelta(hours=n)


def test_full_cascade_to_treatment(session, world):
    case = new_case(session, world)
    assert case.state == "flagged" and case.owner_role == "doctor"
    assert case.due_at == T0 + hours(DEFAULT_DEADLINE_HOURS[CaseState.FLAGGED])

    svc.record_read(
        session, case_id=case.id, reader_id=world.doctor, decision="agree", ai_shown_first=False, now=T0 + hours(1)
    )
    assert case.state == "referred" and case.owner_role == "health_worker" and case.assignee_id is None

    svc.assign(session, case_id=case.id, assignee_id=world.worker, now=T0 + hours(2))
    svc.apply_action(session, case_id=case.id, action="sample_collected", actor_id=world.worker, now=T0 + hours(3))
    assert case.assignee_id == world.worker  # same role keeps the assignee
    svc.apply_action(session, case_id=case.id, action="result_positive", actor_id=world.worker, now=T0 + hours(4))
    svc.apply_action(session, case_id=case.id, action="treatment_started", actor_id=world.worker, now=T0 + hours(5))

    assert (case.state, case.outcome, case.due_at) == ("closed", "treatment_started", None)
    assert case.closed_at == T0 + hours(5)
    kinds = session.scalars(select(Event.kind).where(Event.case_id == case.id)).all()
    assert kinds == ["case_opened", "transition", "assigned", "transition", "transition", "transition"]


def test_below_threshold_is_routine_and_closed(session, world):
    case = new_case(session, world, score=0.2)
    assert (case.state, case.outcome, case.owner_role, case.due_at) == ("routine", "below_threshold", None, None)


def test_subgroup_threshold_is_recorded(session, world):
    case = new_case(session, world, score=0.5, age=65)
    ai = session.scalars(select(AIResult).where(AIResult.study_id == case.study_id)).one()
    assert case.state == "flagged"
    assert (ai.threshold_used, ai.threshold_rules) == (0.45, ["age_60_plus"])


def test_quality_failure_goes_to_radiographer(session, world):
    case = new_case(session, world, score=None, quality_ok=False)
    assert (case.state, case.owner_role) == ("rejected_quality", "radiographer")
    svc.apply_action(session, case_id=case.id, action="retake", actor_id=world.radiographer)
    assert case.outcome == "retaken"


def test_threshold_required_before_ingest(session, world):
    person = svc.register_person(session, site_id=world.site_id, external_ref="X", display_name="X")
    study = svc.register_study(session, person_id=person.id, view="PA")
    with pytest.raises(svc.ValidationError):
        svc.ingest_ai_result(
            session, study_id=study.id, source="other-reader", model_version="1", score=0.9, quality_ok=True
        )


def test_new_threshold_version_applies_to_later_results(session, world):
    svc.set_threshold(session, site_id=world.site_id, source=SOURCE, base=0.95, now=T0 + hours(1))
    case = new_case(session, world, score=0.9, now=T0 + hours(2))
    assert case.state == "routine"


def test_one_ai_result_per_study(session, world):
    case = new_case(session, world)
    with pytest.raises(svc.Conflict):
        svc.ingest_ai_result(
            session, study_id=case.study_id, source=SOURCE, model_version="1", score=0.1, quality_ok=True
        )


def test_duplicate_person_ref_conflicts(session, world):
    svc.register_person(session, site_id=world.site_id, external_ref="DUP", display_name="A")
    with pytest.raises(svc.Conflict):
        svc.register_person(session, site_id=world.site_id, external_ref="DUP", display_name="B")


def test_only_a_doctor_at_the_site_can_read(session, world):
    case = new_case(session, world)
    with pytest.raises(svc.PermissionDenied):
        svc.record_read(session, case_id=case.id, reader_id=world.worker, decision="agree", ai_shown_first=False)
    with pytest.raises(svc.PermissionDenied):
        svc.record_read(session, case_id=case.id, reader_id=world.other_doctor, decision="agree", ai_shown_first=False)


def test_disagree_needs_reason(session, world):
    case = new_case(session, world)
    with pytest.raises(svc.ValidationError):
        svc.record_read(
            session, case_id=case.id, reader_id=world.doctor, decision="disagree", ai_shown_first=True, reason="  "
        )
    svc.record_read(
        session, case_id=case.id, reader_id=world.doctor, decision="disagree", ai_shown_first=True, reason="artefact"
    )
    assert (case.state, case.outcome) == ("closed", "clinician_override")


def test_agree_cannot_bypass_the_read(session, world):
    case = new_case(session, world)
    with pytest.raises(svc.ValidationError):
        svc.apply_action(session, case_id=case.id, action="agree", actor_id=world.supervisor)


def test_wrong_role_cannot_act(session, world):
    case = new_case(session, world)
    svc.record_read(session, case_id=case.id, reader_id=world.doctor, decision="agree", ai_shown_first=False)
    with pytest.raises(svc.PermissionDenied):
        svc.apply_action(session, case_id=case.id, action="sample_collected", actor_id=world.radiographer)
    # Supervisors may act on any case at their site.
    svc.apply_action(session, case_id=case.id, action="sample_collected", actor_id=world.supervisor)


def test_invalid_action_for_state(session, world):
    case = new_case(session, world)
    svc.record_read(session, case_id=case.id, reader_id=world.doctor, decision="agree", ai_shown_first=False)
    with pytest.raises(InvalidTransition):
        svc.apply_action(session, case_id=case.id, action="treatment_started", actor_id=world.worker)


def test_assign_checks_role(session, world):
    case = new_case(session, world)
    with pytest.raises(svc.ValidationError):
        svc.assign(session, case_id=case.id, assignee_id=world.worker)
    svc.assign(session, case_id=case.id, assignee_id=world.doctor)


def test_escalation_then_lost_then_reopen(session, world):
    case = new_case(session, world)
    svc.record_read(session, case_id=case.id, reader_id=world.doctor, decision="agree", ai_shown_first=False, now=T0)
    svc.assign(session, case_id=case.id, assignee_id=world.worker, now=T0)
    referred_hours = DEFAULT_DEADLINE_HOURS[CaseState.REFERRED]

    assert svc.escalate_overdue(session, now=T0 + hours(referred_hours - 1)) == []

    first = T0 + hours(referred_hours + 1)
    assert svc.escalate_overdue(session, now=first)[0]["result"] == "escalated"
    assert (case.escalation_level, case.assignee_id) == (1, world.supervisor)
    assert svc.escalate_overdue(session, now=first) == []  # idempotent

    second = first + hours(referred_hours + 1)
    assert svc.escalate_overdue(session, now=second)[0]["result"] == "marked_lost"
    assert (case.state, case.lost_from, case.owner_role, case.due_at) == ("lost", "referred", "programme_officer", None)
    assert [c.id for c in svc.tasks_for(session, staff_id=world.officer)] == [case.id]

    svc.apply_action(session, case_id=case.id, action="reopen", actor_id=world.officer, now=second)
    assert (case.state, case.lost_from, case.escalation_level) == ("referred", None, 0)
    assert case.due_at == second + hours(referred_hours)


def test_tasks_for_roles(session, world):
    flagged = new_case(session, world)
    referred = new_case(session, world)
    svc.record_read(session, case_id=referred.id, reader_id=world.doctor, decision="agree", ai_shown_first=False)
    new_case(session, world, score=0.1)  # routine: nobody's task

    assert [c.id for c in svc.tasks_for(session, staff_id=world.doctor)] == [flagged.id]
    assert [c.id for c in svc.tasks_for(session, staff_id=world.worker)] == [referred.id]
    assert svc.tasks_for(session, staff_id=world.supervisor) == []
    assert svc.tasks_for(session, staff_id=world.other_doctor) == []


def test_assigned_case_hidden_from_other_staff_of_same_role(session, world):
    other_worker = svc.create_staff(session, site_id=world.site_id, name="HW2", role="health_worker")
    case = new_case(session, world)
    svc.record_read(session, case_id=case.id, reader_id=world.doctor, decision="agree", ai_shown_first=False)
    svc.assign(session, case_id=case.id, assignee_id=world.worker)
    assert svc.tasks_for(session, staff_id=other_worker.id) == []


def test_funnel_counts(session, world):
    treated = new_case(session, world)
    svc.record_read(session, case_id=treated.id, reader_id=world.doctor, decision="agree", ai_shown_first=False)
    for action in ("sample_collected", "result_positive", "treatment_started"):
        svc.apply_action(session, case_id=treated.id, action=action, actor_id=world.worker)
    new_case(session, world)  # still flagged
    new_case(session, world, score=0.1)  # routine

    f = svc.funnel(session, site_id=world.site_id, now=T0)
    assert f["screened"] == 3
    assert f["reached"]["flagged"] == 2
    assert f["reached"]["referred"] == 1
    assert f["reached"]["treatment_started"] == 1
    assert f["current_state"] == {"closed": 1, "flagged": 1, "routine": 1}


def test_message_requires_consent(session, world):
    case = new_case(session, world, consent=False)
    with pytest.raises(svc.PermissionDenied):
        svc.queue_message(
            session,
            case_id=case.id,
            template_id="missed_en",
            fields={"clinic": "City Health Centre", "phone": "0000"},
            actor_id=world.worker,
        )


def test_message_blocks_disease_in_fields(session, world):
    case = new_case(session, world)
    with pytest.raises(svc.ValidationError):
        svc.queue_message(
            session,
            case_id=case.id,
            template_id="missed_en",
            fields={"clinic": "District TB Centre", "phone": "0000"},
            actor_id=world.worker,
        )
    message = svc.queue_message(
        session,
        case_id=case.id,
        template_id="missed_en",
        fields={"clinic": "City Health Centre", "phone": "0000"},
        actor_id=world.worker,
    )
    assert message.status == "queued" and "Person" in message.body


def test_no_message_about_a_finished_case(session, world):
    case = new_case(session, world, score=0.1)  # below threshold: routine, closed
    with pytest.raises(InvalidTransition):
        svc.queue_message(
            session,
            case_id=case.id,
            template_id="missed_en",
            fields={"clinic": "City Health Centre", "phone": "0000"},
            actor_id=world.worker,
        )


def test_person_id_and_name_are_trimmed_and_required(session, world):
    person = svc.register_person(session, site_id=world.site_id, external_ref="  R-1 ", display_name=" Asha ")
    assert (person.external_ref, person.display_name) == ("R-1", "Asha")
    with pytest.raises(svc.Conflict):  # the same ID with stray spaces is the same person
        svc.register_person(session, site_id=world.site_id, external_ref="R-1  ", display_name="Asha")
    with pytest.raises(svc.ValidationError):
        svc.register_person(session, site_id=world.site_id, external_ref="   ", display_name="Asha")
