"""Case workflow: states, allowed actions, owners, deadlines and escalation.

Pure logic with no database or web dependencies, so the rules live in one
place and can be read, tested and changed without touching storage.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from types import MappingProxyType


class CaseState(StrEnum):
    REJECTED_QUALITY = "rejected_quality"  # image unusable; needs a re-take
    ROUTINE = "routine"  # scored below the site threshold; no follow-up
    FLAGGED = "flagged"  # at or above threshold; waiting for a clinician's call
    REFERRED = "referred"  # clinician agreed; waiting for a confirmatory sample/test
    SAMPLE_COLLECTED = "sample_collected"  # waiting for the confirmatory result
    CONFIRMED = "confirmed"  # confirmed; waiting for treatment to start
    LOST = "lost"  # deadlines missed after escalation; can be reopened
    CLOSED = "closed"  # finished, with an outcome


class Action(StrEnum):
    AGREE = "agree"
    DISAGREE = "disagree"
    RETAKE = "retake"
    SAMPLE_COLLECTED = "sample_collected"
    RESULT_POSITIVE = "result_positive"
    RESULT_NEGATIVE = "result_negative"
    TREATMENT_STARTED = "treatment_started"
    DECLINED = "declined"
    TRANSFERRED = "transferred"
    REOPEN = "reopen"


class Outcome(StrEnum):
    BELOW_THRESHOLD = "below_threshold"
    CLINICIAN_OVERRIDE = "clinician_override"
    RETAKEN = "retaken"
    NEGATIVE = "negative"
    TREATMENT_STARTED = "treatment_started"
    DECLINED = "declined"
    TRANSFERRED = "transferred"


class Role(StrEnum):
    RADIOGRAPHER = "radiographer"
    DOCTOR = "doctor"
    HEALTH_WORKER = "health_worker"
    SUPERVISOR = "supervisor"
    PROGRAMME_OFFICER = "programme_officer"


TERMINAL_STATES = frozenset({CaseState.ROUTINE, CaseState.CLOSED})
OPEN_STATES = frozenset(set(CaseState) - TERMINAL_STATES)

# Actions that only a clinician's recorded read may trigger (see services.record_read).
CLINICIAN_ACTIONS = frozenset({Action.AGREE, Action.DISAGREE})


class InvalidTransition(ValueError):
    """The action is not allowed from the case's current state."""


@dataclass(frozen=True)
class Transition:
    to: CaseState
    outcome: Outcome | None = None


def _build_transitions() -> Mapping[tuple[CaseState, Action], Transition]:
    table: dict[tuple[CaseState, Action], Transition] = {
        (CaseState.REJECTED_QUALITY, Action.RETAKE): Transition(CaseState.CLOSED, Outcome.RETAKEN),
        (CaseState.FLAGGED, Action.AGREE): Transition(CaseState.REFERRED),
        (CaseState.FLAGGED, Action.DISAGREE): Transition(CaseState.CLOSED, Outcome.CLINICIAN_OVERRIDE),
        (CaseState.REFERRED, Action.SAMPLE_COLLECTED): Transition(CaseState.SAMPLE_COLLECTED),
        (CaseState.REFERRED, Action.DECLINED): Transition(CaseState.CLOSED, Outcome.DECLINED),
        (CaseState.SAMPLE_COLLECTED, Action.RESULT_POSITIVE): Transition(CaseState.CONFIRMED),
        (CaseState.SAMPLE_COLLECTED, Action.RESULT_NEGATIVE): Transition(CaseState.CLOSED, Outcome.NEGATIVE),
        (CaseState.CONFIRMED, Action.TREATMENT_STARTED): Transition(CaseState.CLOSED, Outcome.TREATMENT_STARTED),
        (CaseState.CONFIRMED, Action.DECLINED): Transition(CaseState.CLOSED, Outcome.DECLINED),
    }
    # A person can move to another provider at any point while the case is open.
    for state in (
        CaseState.FLAGGED,
        CaseState.REFERRED,
        CaseState.SAMPLE_COLLECTED,
        CaseState.CONFIRMED,
        CaseState.LOST,
    ):
        table[(state, Action.TRANSFERRED)] = Transition(CaseState.CLOSED, Outcome.TRANSFERRED)
    return MappingProxyType(table)


TRANSITIONS = _build_transitions()

OWNER_ROLE: Mapping[CaseState, Role] = MappingProxyType(
    {
        CaseState.REJECTED_QUALITY: Role.RADIOGRAPHER,
        CaseState.FLAGGED: Role.DOCTOR,
        CaseState.REFERRED: Role.HEALTH_WORKER,
        CaseState.SAMPLE_COLLECTED: Role.HEALTH_WORKER,
        CaseState.CONFIRMED: Role.HEALTH_WORKER,
        CaseState.LOST: Role.PROGRAMME_OFFICER,
    }
)

# States a lost case may be reopened into: back to wherever it was dropped.
# These are exactly the waiting states, i.e. the ones that carry a deadline.
REOPENABLE_FROM = frozenset(
    {
        CaseState.REJECTED_QUALITY,
        CaseState.FLAGGED,
        CaseState.REFERRED,
        CaseState.SAMPLE_COLLECTED,
        CaseState.CONFIRMED,
    }
)


def next_state(state: CaseState, action: Action, *, lost_from: CaseState | None = None) -> Transition:
    """Return the transition for ``action`` from ``state`` or raise InvalidTransition.

    Reopening a lost case returns it to the state it was lost from, so a person
    who had already given a sample isn't sent back to the start.
    """
    if state is CaseState.LOST and action is Action.REOPEN:
        if lost_from not in REOPENABLE_FROM:
            raise InvalidTransition(f"cannot reopen: case was lost from {lost_from!r}")
        return Transition(lost_from)
    try:
        return TRANSITIONS[(state, action)]
    except KeyError:
        raise InvalidTransition(f"action {action.value!r} is not allowed from state {state.value!r}") from None


def allowed_actions(state: CaseState) -> list[Action]:
    actions = [action for (s, action) in TRANSITIONS if s is state]
    if state is CaseState.LOST:
        actions.append(Action.REOPEN)
    return actions


# Placeholder deadlines in hours. They must be agreed with the programme
# (for example a district TB officer); no published source sets them.
DEFAULT_DEADLINE_HOURS: Mapping[CaseState, int] = MappingProxyType(
    {
        CaseState.REJECTED_QUALITY: 24,
        CaseState.FLAGGED: 24,
        CaseState.REFERRED: 48,
        CaseState.SAMPLE_COLLECTED: 72,
        CaseState.CONFIRMED: 168,
    }
)


@dataclass(frozen=True)
class DeadlinePolicy:
    hours: Mapping[CaseState, int] = field(default_factory=lambda: DEFAULT_DEADLINE_HOURS)
    # How many times a missed deadline is escalated before the case is marked lost.
    max_escalations: int = 1

    def __post_init__(self) -> None:
        if self.max_escalations < 0:
            raise ValueError("max_escalations must be zero or more")
        for state, hours in self.hours.items():
            if hours <= 0:
                raise ValueError(f"deadline for {state.value} must be positive")

    def due_at(self, state: CaseState, start: datetime) -> datetime | None:
        hours = self.hours.get(state)
        return None if hours is None else start + timedelta(hours=hours)


@dataclass(frozen=True)
class EscalationStep:
    mark_lost: bool
    new_level: int
    new_due_at: datetime | None


def escalate(state: CaseState, level: int, now: datetime, policy: DeadlinePolicy) -> EscalationStep:
    """Decide what happens when a case in ``state`` misses its deadline."""
    if state not in policy.hours:
        raise InvalidTransition(f"state {state.value!r} has no deadline to miss")
    if level >= policy.max_escalations:
        return EscalationStep(mark_lost=True, new_level=level, new_due_at=None)
    return EscalationStep(mark_lost=False, new_level=level + 1, new_due_at=policy.due_at(state, now))
