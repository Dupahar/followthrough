"""Calibrate a site's threshold for one AI reader from local validation data.

Input is one row per screened person who got a confirmatory test regardless
of the AI score: the reader's score and the confirmed result, optionally age
and prior TB. Output is sensitivity and specificity at every candidate
threshold, with Wilson 95% confidence intervals, a recommended threshold for
everyone and for the two groups the triage rules can treat differently
(aged 60+ and previously treated), and warnings about the data.

The default targets are the WHO target product profile for a TB triage test:
sensitivity at least 90% and specificity at least 70%. The threshold rule
matches triage: a person is flagged when ``score >= threshold``.

Only data where everyone was tested gives unbiased estimates. Outcomes
collected from routine follow-up are biased, because only flagged people get
tested; the calibration screen says so.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from followthrough.triage import OLDER_AGE_YEARS

WHO_MIN_SENSITIVITY = 0.90
WHO_MIN_SPECIFICITY = 0.70
MAX_ROWS = 100_000
MIN_POSITIVES_FOR_PRECISION = 30  # below this the sensitivity interval is wider than about +/-10 points
MIN_SUBGROUP_POSITIVES = 10
_Z95 = 1.959963984540054
_TRUE = {"1", "true", "yes", "y", "positive", "pos"}
_FALSE = {"0", "false", "no", "n", "negative", "neg"}


class CalibrationError(ValueError):
    """The data can't be used for calibration; the message says why."""


@dataclass(frozen=True)
class Row:
    score: float
    positive: bool
    age_years: int | None = None
    prior_tb: bool = False


@dataclass(frozen=True)
class OperatingPoint:
    threshold: float
    tp: int
    fn: int
    fp: int
    tn: int
    sensitivity: float | None
    sensitivity_ci: tuple[float, float] | None
    specificity: float | None
    specificity_ci: tuple[float, float] | None
    flag_rate: float

    @property
    def meets_targets(self) -> bool:
        return (
            self.sensitivity is not None
            and self.specificity is not None
            and self.sensitivity >= WHO_MIN_SENSITIVITY
            and self.specificity >= WHO_MIN_SPECIFICITY
        )

    def as_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["meets_targets"] = self.meets_targets
        return out


def wilson_interval(successes: int, total: int, z: float = _Z95) -> tuple[float, float] | None:
    """Wilson score interval for a proportion; reliable at small n and near 0 or 1."""
    if total <= 0:
        return None
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return (round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4))


def operating_point(rows: Sequence[Row], threshold: float) -> OperatingPoint:
    tp = fn = fp = tn = 0
    for row in rows:
        flagged = row.score >= threshold
        if row.positive:
            tp += flagged
            fn += not flagged
        else:
            fp += flagged
            tn += not flagged
    positives, negatives = tp + fn, fp + tn
    return OperatingPoint(
        threshold=round(threshold, 4),
        tp=tp,
        fn=fn,
        fp=fp,
        tn=tn,
        sensitivity=round(tp / positives, 4) if positives else None,
        sensitivity_ci=wilson_interval(tp, positives),
        specificity=round(tn / negatives, 4) if negatives else None,
        specificity_ci=wilson_interval(tn, negatives),
        flag_rate=round((tp + fp) / len(rows), 4) if rows else 0.0,
    )


def candidate_thresholds(step: float = 0.01) -> list[float]:
    count = round(1 / step)
    return [round(i * step, 4) for i in range(1, count)]


def sweep(rows: Sequence[Row], thresholds: Iterable[float] | None = None) -> list[OperatingPoint]:
    return [operating_point(rows, t) for t in (thresholds or candidate_thresholds())]


def auc(rows: Sequence[Row]) -> float | None:
    """Area under the ROC curve (probability a positive outscores a negative; ties count half)."""
    pos = sorted(r.score for r in rows if r.positive)
    neg = sorted(r.score for r in rows if not r.positive)
    if not pos or not neg:
        return None
    wins = 0.0
    i = j = 0
    # Two-pointer count over sorted lists: O(n log n) overall.
    for p in pos:
        while i < len(neg) and neg[i] < p:
            i += 1
        j = max(j, i)
        while j < len(neg) and neg[j] <= p:
            j += 1
        wins += i + 0.5 * (j - i)
    return round(wins / (len(pos) * len(neg)), 4)


def recommend(
    points: Sequence[OperatingPoint], *, min_sensitivity: float = WHO_MIN_SENSITIVITY
) -> OperatingPoint | None:
    """The highest threshold that still reaches the sensitivity target.

    The highest such threshold flags the fewest people, so it has the best
    specificity among the thresholds that miss no more cases than allowed.
    """
    eligible = [p for p in points if p.sensitivity is not None and p.sensitivity >= min_sensitivity]
    return max(eligible, key=lambda p: p.threshold) if eligible else None


def _group_report(rows: Sequence[Row], min_sensitivity: float) -> dict[str, Any]:
    positives = sum(r.positive for r in rows)
    points = sweep(rows)
    chosen = recommend(points, min_sensitivity=min_sensitivity) if positives else None
    return {
        "n": len(rows),
        "positives": positives,
        "negatives": len(rows) - positives,
        "auc": auc(rows),
        "recommended": chosen.as_dict() if chosen else None,
        "curve": [p.as_dict() for p in points],
    }


def calibrate(rows: Sequence[Row], *, min_sensitivity: float = WHO_MIN_SENSITIVITY) -> dict[str, Any]:
    """Full calibration report for everyone and for the two triage subgroups."""
    if not 0.5 <= min_sensitivity < 1:
        raise CalibrationError("the sensitivity target must be between 0.5 and 1")
    positives = sum(r.positive for r in rows)
    if positives == 0 or positives == len(rows):
        raise CalibrationError("the data needs both confirmed positive and confirmed negative people")

    warnings: list[str] = []
    if positives < MIN_POSITIVES_FOR_PRECISION:
        warnings.append(
            f"Only {positives} confirmed positives: the sensitivity estimate is imprecise "
            f"(aim for at least {MIN_POSITIVES_FOR_PRECISION}). Read the confidence intervals."
        )
    report: dict[str, Any] = {
        "targets": {"min_sensitivity": min_sensitivity, "min_specificity": WHO_MIN_SPECIFICITY},
        "all": _group_report(rows, min_sensitivity),
        "subgroups": {},
        "warnings": warnings,
    }
    if report["all"]["recommended"] is None:  # pragma: no cover - threshold 0.01 flags almost everyone
        warnings.append("No threshold reaches the sensitivity target with this reader.")
    elif not report["all"]["recommended"]["meets_targets"]:
        warnings.append(
            "At the recommended threshold, specificity is below the WHO target of 70%: "
            "many people without TB would be referred for testing."
        )

    groups = {
        "age_60_plus": [r for r in rows if r.age_years is not None and r.age_years >= OLDER_AGE_YEARS],
        "prior_tb": [r for r in rows if r.prior_tb],
    }
    for name, group in groups.items():
        group_positives = sum(r.positive for r in group)
        if group_positives < MIN_SUBGROUP_POSITIVES or group_positives == len(group):
            if group:
                warnings.append(
                    f"Too few confirmed positives ({group_positives}) to calibrate the "
                    f"{name.replace('_', ' ')} group separately; it uses the base threshold."
                )
            continue
        report["subgroups"][name] = _group_report(group, min_sensitivity)
    return report


def suggested_rule(report: dict[str, Any]) -> dict[str, float | None]:
    """Threshold values to save, from a report. Subgroup values only when lower than the base."""
    base = report["all"]["recommended"]
    if base is None:  # pragma: no cover - see calibrate()
        raise CalibrationError("no threshold reaches the sensitivity target")
    rule: dict[str, float | None] = {"base": base["threshold"], "age_60_plus": None, "prior_tb": None}
    for name in ("age_60_plus", "prior_tb"):
        group = report["subgroups"].get(name)
        if group and group["recommended"] and group["recommended"]["threshold"] < base["threshold"]:
            rule[name] = group["recommended"]["threshold"]
    return rule


def _parse_bool(value: str, *, line: int, column: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise CalibrationError(f"line {line}: {column} must be yes/no, true/false, 1/0 or positive/negative")


def parse_csv(text: str) -> list[Row]:
    """Read ``score,label[,age][,prior_tb]`` with a header row. Other columns are ignored."""
    reader = csv.DictReader(io.StringIO(text.strip()))
    columns = {c.strip().lower(): c for c in (reader.fieldnames or [])}
    if "score" not in columns or "label" not in columns:
        raise CalibrationError("the first line must be a header with at least the columns: score,label")
    rows: list[Row] = []
    for number, record in enumerate(reader, start=2):
        if len(rows) >= MAX_ROWS:
            raise CalibrationError(f"at most {MAX_ROWS} rows are supported")
        raw_score = (record.get(columns["score"]) or "").strip()
        try:
            score = float(raw_score)
        except ValueError:
            raise CalibrationError(f"line {number}: score {raw_score!r} is not a number") from None
        if not 0 <= score <= 1 or math.isnan(score):
            raise CalibrationError(f"line {number}: score must be between 0 and 1")
        positive = _parse_bool(record.get(columns["label"]) or "", line=number, column="label")
        age: int | None = None
        if "age" in columns and (raw_age := (record.get(columns["age"]) or "").strip()):
            if not raw_age.isdigit() or int(raw_age) > 130:
                raise CalibrationError(f"line {number}: age must be a whole number of years")
            age = int(raw_age)
        prior = False
        if "prior_tb" in columns and (raw_prior := (record.get(columns["prior_tb"]) or "").strip()):
            prior = _parse_bool(raw_prior, line=number, column="prior_tb")
        rows.append(Row(score=score, positive=positive, age_years=age, prior_tb=prior))
    if not rows:
        raise CalibrationError("the file has a header but no data rows")
    return rows
