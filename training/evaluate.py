"""Score a model's predictions: overall, and for each group that matters.

    python -m training.evaluate runs/NAME/predictions-test.csv [--min-sensitivity 0.9]

Reads the CSV a training run writes (image, patient_id, label, score, site,
age, prior_tb, view) and reports AUC plus sensitivity and specificity with
95% confidence intervals at the threshold that reaches the sensitivity
target, using the same maths as the app's calibration screen.

Groups: everyone, each site, aged 60+, previously treated, AP films. A model
that looks good overall and poor in one group is the usual way these fail.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

from followthrough import calibration
from followthrough.triage import OLDER_AGE_YEARS

MIN_GROUP = 20  # smaller groups are reported as too small rather than with a misleading number


def read_predictions(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        for record in csv.DictReader(f):
            rows.append(
                {
                    "label": int(record["label"]),
                    "score": float(record["score"]),
                    "site": record.get("site") or "",
                    "age": int(record["age"]) if record.get("age") else None,
                    "prior_tb": record.get("prior_tb") in ("1", "True", "true"),
                    "view": (record.get("view") or "PA").upper(),
                }
            )
    if not rows:
        raise SystemExit(f"{path} has no predictions")
    return rows


def group_metrics(rows: list[dict[str, Any]], threshold: float | None, min_sensitivity: float) -> dict[str, Any]:
    """AUC for the group, and how it does at the overall threshold (or its own, for 'all')."""
    data = [calibration.Row(score=r["score"], positive=bool(r["label"])) for r in rows]
    positives = sum(r["label"] for r in rows)
    out: dict[str, Any] = {"films": len(rows), "positive": positives}
    if len(rows) < MIN_GROUP or positives in (0, len(rows)):
        out["note"] = "too few films, or only one class, to measure"
        return out
    out["auc"] = calibration.auc(data)
    if threshold is None:
        chosen = calibration.recommend(calibration.sweep(data), min_sensitivity=min_sensitivity)
        if chosen is None:
            out["note"] = "no threshold reaches the sensitivity target"
            return out
        threshold = chosen.threshold
    point = calibration.operating_point(data, threshold)
    out.update(
        threshold=point.threshold,
        sensitivity=point.sensitivity,
        sensitivity_ci=point.sensitivity_ci,
        specificity=point.specificity,
        specificity_ci=point.specificity_ci,
        flag_rate=point.flag_rate,
        meets_who_targets=point.meets_targets,
    )
    return out


def evaluate(rows: list[dict[str, Any]], min_sensitivity: float = calibration.WHO_MIN_SENSITIVITY) -> dict[str, Any]:
    overall = group_metrics(rows, None, min_sensitivity)
    threshold = overall.get("threshold")
    groups: dict[str, list[dict[str, Any]]] = {
        "age_60_plus": [r for r in rows if r["age"] is not None and r["age"] >= OLDER_AGE_YEARS],
        "prior_tb": [r for r in rows if r["prior_tb"]],
        "ap_view": [r for r in rows if r["view"] == "AP"],
    }
    for site in sorted({r["site"] for r in rows if r["site"]}):
        groups[f"site:{site}"] = [r for r in rows if r["site"] == site]
    report = {"all": overall}
    if threshold is not None:
        # Every group is judged at the one threshold a clinic would actually use.
        report.update(
            {name: group_metrics(group, threshold, min_sensitivity) for name, group in groups.items() if group}
        )
    return report


def _line(name: str, m: dict[str, Any]) -> str:
    if "sensitivity" not in m:
        return f"{name:22} {m['films']:5} films  {m.get('note', '')}"
    lo, hi = m["sensitivity_ci"]
    slo, shi = m["specificity_ci"]
    return (
        f"{name:22} {m['films']:5} films  AUC {m['auc']:.3f}  "
        f"sens {m['sensitivity']:.0%} ({lo:.0%}-{hi:.0%})  spec {m['specificity']:.0%} ({slo:.0%}-{shi:.0%})"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--min-sensitivity", type=float, default=calibration.WHO_MIN_SENSITIVITY)
    args = parser.parse_args(argv)
    report = evaluate(read_predictions(args.predictions), args.min_sensitivity)
    threshold = report["all"].get("threshold")
    print(f"threshold for {args.min_sensitivity:.0%} sensitivity overall: {threshold}")
    for name, metrics in report.items():
        print(_line(name, metrics))
    out = args.predictions.with_suffix(".metrics.json")
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
