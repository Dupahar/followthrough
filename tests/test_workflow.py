from datetime import datetime, timedelta

import pytest

from followthrough.workflow import (
    DEFAULT_DEADLINE_HOURS,
    OWNER_ROLE,
    REOPENABLE_FROM,
    TRANSITIONS,
    Action,
    CaseState,
    DeadlinePolicy,
    InvalidTransition,
    Outcome,
    allowed_actions,
    escalate,
    next_state,
)

NOW = datetime(2027, 1, 1, 12, 0)


def test_happy_path_to_treatment():
    state = CaseState.FLAGGED
    for action in (Action.AGREE, Action.SAMPLE_COLLECTED, Action.RESULT_POSITIVE):
        state = next_state(state, action).to
    final = next_state(state, Action.TREATMENT_STARTED)
    assert (final.to, final.outcome) == (CaseState.CLOSED, Outcome.TREATMENT_STARTED)


@pytest.mark.parametrize("state", [CaseState.ROUTINE, CaseState.CLOSED])
def test_terminal_states_allow_nothing(state):
    assert allowed_actions(state) == []
    with pytest.raises(InvalidTransition):
        next_state(state, Action.AGREE)


def test_invalid_action_raises():
    with pytest.raises(InvalidTransition):
        next_state(CaseState.REFERRED, Action.RESULT_POSITIVE)


def test_reopen_returns_to_where_case_was_lost():
    assert (
        next_state(CaseState.LOST, Action.REOPEN, lost_from=CaseState.SAMPLE_COLLECTED).to is CaseState.SAMPLE_COLLECTED
    )


@pytest.mark.parametrize("lost_from", [None, CaseState.CLOSED, CaseState.LOST])
def test_reopen_needs_a_valid_origin(lost_from):
    with pytest.raises(InvalidTransition):
        next_state(CaseState.LOST, Action.REOPEN, lost_from=lost_from)


def test_lost_case_can_be_transferred_or_reopened():
    assert set(allowed_actions(CaseState.LOST)) == {Action.TRANSFERRED, Action.REOPEN}


def test_tables_are_consistent():
    # Every waiting state has an owner and a deadline, and only those can be lost from.
    waiting = set(DEFAULT_DEADLINE_HOURS)
    assert waiting == set(OWNER_ROLE) - {CaseState.LOST}
    assert waiting == REOPENABLE_FROM
    # Every transition into CLOSED carries an outcome.
    for transition in TRANSITIONS.values():
        assert (transition.to is CaseState.CLOSED) == (transition.outcome is not None)
    # Every non-terminal state has a way out.
    for state in set(CaseState) - {CaseState.ROUTINE, CaseState.CLOSED}:
        assert allowed_actions(state), state


def test_escalate_then_lose():
    policy = DeadlinePolicy(max_escalations=1)
    first = escalate(CaseState.REFERRED, 0, NOW, policy)
    assert not first.mark_lost and first.new_level == 1
    assert first.new_due_at == NOW + timedelta(hours=DEFAULT_DEADLINE_HOURS[CaseState.REFERRED])
    second = escalate(CaseState.REFERRED, 1, NOW, policy)
    assert second.mark_lost and second.new_due_at is None


def test_zero_escalations_loses_immediately():
    assert escalate(CaseState.FLAGGED, 0, NOW, DeadlinePolicy(max_escalations=0)).mark_lost


def test_cannot_escalate_state_without_deadline():
    with pytest.raises(InvalidTransition):
        escalate(CaseState.CLOSED, 0, NOW, DeadlinePolicy())


@pytest.mark.parametrize("kwargs", [{"max_escalations": -1}, {"hours": {CaseState.FLAGGED: 0}}])
def test_policy_validation(kwargs):
    with pytest.raises(ValueError):
        DeadlinePolicy(**kwargs)
