"""Turn an AI reader's score into a triage decision.

The score itself comes from an external, separately licensed reader (for
example DeepCXR or qXR). Scores from different products, and from different
versions of the same product, are not comparable, so thresholds are set per
site *and* per score source, and every decision records the threshold used.

Evidence behind the rules here:
- Thresholds must be calibrated locally (WHO TDR calibration toolkit).
- AI TB readers performed worse in people over 60 and people previously
  treated for TB (Qin et al., Lancet Digital Health 2021), so programmes may
  set a lower (more sensitive) threshold for those groups.
- DeepCXR reports reduced performance on AP-view films, and adult-trained
  models may not be validated for children.
"""

from __future__ import annotations

from dataclasses import dataclass

from followthrough.workflow import CaseState

OLDER_AGE_YEARS = 60
PAEDIATRIC_AGE_YEARS = 15


class TriageError(ValueError):
    """Inputs to triage are invalid."""


def _check_unit_interval(name: str, value: float | None) -> None:
    if value is not None and not 0.0 <= value <= 1.0:
        raise TriageError(f"{name} must be between 0 and 1, got {value}")


@dataclass(frozen=True)
class PersonFactors:
    age_years: int | None
    prior_tb: bool


@dataclass(frozen=True)
class ThresholdRule:
    """A site's threshold for one score source, with optional subgroup overrides."""

    base: float
    age_60_plus: float | None = None
    prior_tb: float | None = None

    def __post_init__(self) -> None:
        _check_unit_interval("base", self.base)
        _check_unit_interval("age_60_plus", self.age_60_plus)
        _check_unit_interval("prior_tb", self.prior_tb)

    def for_person(self, factors: PersonFactors) -> tuple[float, tuple[str, ...]]:
        """Return the threshold to apply and which rules it came from.

        When several rules apply, the lowest (most sensitive) threshold wins:
        the subgroup overrides exist to avoid missing people the model is known
        to under-detect.
        """
        candidates: list[tuple[float, str]] = [(self.base, "base")]
        if self.age_60_plus is not None and factors.age_years is not None and factors.age_years >= OLDER_AGE_YEARS:
            candidates.append((self.age_60_plus, "age_60_plus"))
        if self.prior_tb is not None and factors.prior_tb:
            candidates.append((self.prior_tb, "prior_tb"))
        lowest = min(value for value, _ in candidates)
        return lowest, tuple(name for value, name in candidates if value == lowest)


@dataclass(frozen=True)
class TriageDecision:
    state: CaseState
    threshold: float | None
    rules: tuple[str, ...]
    warnings: tuple[str, ...]


def triage(
    *,
    score: float | None,
    quality_ok: bool,
    view: str,
    rule: ThresholdRule,
    factors: PersonFactors,
) -> TriageDecision:
    warnings: list[str] = []
    if view.upper() == "AP":
        warnings.append("AP-view film: AI readers report reduced accuracy on AP views.")
    if factors.age_years is not None and factors.age_years < PAEDIATRIC_AGE_YEARS:
        warnings.append("Child: check the AI reader is validated for this age group.")

    if not quality_ok:
        return TriageDecision(CaseState.REJECTED_QUALITY, None, (), tuple(warnings))
    if score is None:
        raise TriageError("a score is required when the image passed the quality check")
    _check_unit_interval("score", score)

    threshold, rules = rule.for_person(factors)
    state = CaseState.FLAGGED if score >= threshold else CaseState.ROUTINE
    return TriageDecision(state, threshold, rules, tuple(warnings))
