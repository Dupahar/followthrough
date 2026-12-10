import pytest

from followthrough.triage import PersonFactors, ThresholdRule, TriageError, triage
from followthrough.workflow import CaseState

RULE = ThresholdRule(base=0.6, age_60_plus=0.45, prior_tb=0.5)
ADULT = PersonFactors(age_years=40, prior_tb=False)


def run(score, *, quality_ok=True, view="PA", factors=ADULT, rule=RULE):
    return triage(score=score, quality_ok=quality_ok, view=view, rule=rule, factors=factors)


def test_at_threshold_is_flagged():
    assert run(0.6).state is CaseState.FLAGGED
    assert run(0.5999).state is CaseState.ROUTINE


def test_older_person_gets_lower_threshold():
    decision = run(0.5, factors=PersonFactors(age_years=60, prior_tb=False))
    assert decision.state is CaseState.FLAGGED
    assert decision.threshold == 0.45 and decision.rules == ("age_60_plus",)


def test_lowest_applicable_threshold_wins():
    decision = run(0.47, factors=PersonFactors(age_years=70, prior_tb=True))
    assert decision.threshold == 0.45 and decision.state is CaseState.FLAGGED


def test_unknown_age_uses_base():
    decision = run(0.5, factors=PersonFactors(age_years=None, prior_tb=False))
    assert decision.threshold == 0.6 and decision.state is CaseState.ROUTINE


def test_quality_failure_needs_retake_and_no_score():
    decision = run(None, quality_ok=False)
    assert decision.state is CaseState.REJECTED_QUALITY and decision.threshold is None


def test_score_required_when_quality_ok():
    with pytest.raises(TriageError):
        run(None)


@pytest.mark.parametrize("score", [-0.1, 1.1])
def test_score_out_of_range(score):
    with pytest.raises(TriageError):
        run(score)


def test_warnings_for_ap_view_and_child():
    decision = run(0.1, view="ap", factors=PersonFactors(age_years=9, prior_tb=False))
    assert len(decision.warnings) == 2


@pytest.mark.parametrize("kwargs", [{"base": 1.5}, {"base": 0.5, "prior_tb": -0.2}])
def test_rule_validation(kwargs):
    with pytest.raises(TriageError):
        ThresholdRule(**kwargs)
