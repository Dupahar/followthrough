"""Train a TB scoring layer ("head") on top of the built-in reader's features.

The built-in reader is a general chest X-ray model. This fits one logistic
regression on its 1,024 image features using two public TB datasets, so the
demo can score "TB-suggestive" instead of "general abnormal findings":

- Shenzhen (662 films, 336 TB): used for training and cross-validation.
- Montgomery County (138 films, 58 TB): never trained on; the external test.

Both are from the U.S. National Library of Medicine (Jaeger et al., Quant
Imaging Med Surg 2014). Download them with ``python tools/fetch_tb_datasets.py``
(resumable; it refuses the error pages the server sometimes sends), unpack, then:

    python tools/train_tb_head.py --shenzhen DIR --montgomery DIR [--out build/tb-head]

It needs no GPU and no PyTorch: features come from the exported ONNX trunk
(tools/export_model.py). In the file names, ``_1.png`` is TB and ``_0.png``
is normal.

RESEARCH AND DEMO ONLY. Two small datasets from two hospitals say little
about any other clinic; this head is not validated for clinical use.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from followthrough import calibration  # noqa: E402
from followthrough.reader import (  # noqa: E402
    SCREENING_FINDINGS,
    Reader,
    ReaderError,
    load_grayscale,
    op_norm,
    preprocess,
)

SEED = 7
FOLDS = 5
L2_GRID = (0.01, 0.03, 0.1, 0.3, 1.0, 3.0)


def find_films(folder: Path) -> list[tuple[Path, int]]:
    """Every ``*_0.png`` (normal) and ``*_1.png`` (TB) under ``folder``."""
    films = []
    for path in sorted(folder.rglob("*.png")):
        stem = path.stem
        if stem.endswith(("_0", "_1")) and "mask" not in stem.lower() and "mask" not in str(path.parent).lower():
            films.append((path, int(stem[-1])))
    if not films:
        raise SystemExit(f"no films named *_0.png or *_1.png under {folder}")
    return films


def features_for(
    reader: Reader, films: list[tuple[Path, int]], cache: Path
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Pooled trunk features for each film (cached, since this is the slow part)."""
    if cache.exists():
        saved = np.load(cache, allow_pickle=False)
        if list(saved["names"]) == [p.name for p, _ in films]:
            return saved["x"], saved["y"], list(saved["names"])
    xs, ys, names = [], [], []
    for i, (path, label) in enumerate(films, 1):
        try:
            image = preprocess(load_grayscale(path.read_bytes()))
        except ReaderError as exc:
            print(f"  skipped {path.name}: {exc}")
            continue
        out = reader.predict_array(image)["features"]  # (1024, 7, 7)
        xs.append(out.reshape(out.shape[0], -1).mean(axis=1))
        ys.append(label)
        names.append(path.name)
        if i % 100 == 0:
            print(f"  {i}/{len(films)} films")
    x, y = np.stack(xs).astype(np.float64), np.array(ys, dtype=np.int64)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, x=x, y=y, names=np.array(names))
    return x, y, names


def fit_logistic(x: np.ndarray, y: np.ndarray, l2: float, steps: int = 100) -> tuple[np.ndarray, float]:
    """L2-regularised logistic regression by Newton's method (the bias is not penalised)."""
    n, d = x.shape
    xb = np.hstack([x, np.ones((n, 1))])
    penalty = np.full(d + 1, l2)
    penalty[-1] = 0.0
    theta = np.zeros(d + 1)

    def loss(t: np.ndarray) -> float:
        z = xb @ t
        return float(np.mean(np.logaddexp(0, z) - y * z) + 0.5 * np.sum(penalty * t * t))

    current = loss(theta)
    for _ in range(steps):
        p = 1.0 / (1.0 + np.exp(-(xb @ theta)))
        grad = xb.T @ (p - y) / n + penalty * theta
        hess = (xb.T * (p * (1 - p))) @ xb / n + np.diag(penalty + 1e-9)
        step = np.linalg.solve(hess, grad)
        scale = 1.0
        while scale > 1e-4 and loss(theta - scale * step) > current:  # backtrack if a full step overshoots
            scale /= 2
        theta = theta - scale * step
        new = loss(theta)
        if current - new < 1e-10:
            break
        current = new
    return theta[:-1], float(theta[-1])


def standardise(train: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return train.mean(axis=0), train.std(axis=0) + 1e-6


def scores(x: np.ndarray, weight: np.ndarray, bias: float) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-(x @ weight + bias)))


def auc_of(y: np.ndarray, s: np.ndarray) -> float:
    rows = [calibration.Row(score=float(v), positive=bool(t)) for t, v in zip(y, s, strict=True)]
    value = calibration.auc(rows)
    if value is None:
        raise SystemExit("need both TB and normal films to measure AUC")
    return value


def cross_validate(x: np.ndarray, y: np.ndarray, l2: float) -> np.ndarray:
    """Out-of-fold scores: each film is scored by a model that never saw it."""
    rng = np.random.default_rng(SEED)
    fold = np.empty(len(y), dtype=int)
    for label in (0, 1):  # keep the TB share the same in every fold
        idx = rng.permutation(np.flatnonzero(y == label))
        fold[idx] = np.arange(len(idx)) % FOLDS
    out = np.empty(len(y))
    for k in range(FOLDS):
        train, test = fold != k, fold == k
        mean, std = standardise(x[train])
        weight, bias = fit_logistic((x[train] - mean) / std, y[train], l2)
        out[test] = scores((x[test] - mean) / std, weight, bias)
    return out


def report(name: str, y: np.ndarray, s: np.ndarray) -> dict:
    rows = [calibration.Row(score=float(v), positive=bool(t)) for t, v in zip(y, s, strict=True)]
    result = calibration.calibrate(rows)
    chosen = result["all"]["recommended"]
    summary = {"films": len(y), "tb": int(y.sum()), "auc": result["all"]["auc"], "at_90_sensitivity": chosen}
    print(f"{name}: {len(y)} films, {int(y.sum())} TB, AUC {summary['auc']}")
    if chosen:
        print(
            f"  at threshold {chosen['threshold']}: sensitivity {chosen['sensitivity']:.0%} "
            f"(95% CI {chosen['sensitivity_ci'][0]:.0%}-{chosen['sensitivity_ci'][1]:.0%}), "
            f"specificity {chosen['specificity']:.0%} "
            f"(95% CI {chosen['specificity_ci'][0]:.0%}-{chosen['specificity_ci'][1]:.0%})"
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shenzhen", type=Path, required=True)
    parser.add_argument("--montgomery", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=ROOT / "build" / "model")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "tb-head")
    args = parser.parse_args()

    reader = Reader(args.model)
    print("extracting features (cached after the first run)")
    xs, ys, _ = features_for(reader, find_films(args.shenzhen), args.out / "shenzhen-features.npz")
    xm, ym, _ = features_for(reader, find_films(args.montgomery), args.out / "montgomery-features.npz")

    print("\nchoosing the regularisation strength by 5-fold cross-validation on Shenzhen")
    by_l2 = {l2: auc_of(ys, cross_validate(xs, ys, l2)) for l2 in L2_GRID}
    for l2, value in by_l2.items():
        print(f"  l2={l2:<5} cross-validated AUC {value}")
    best = max(by_l2, key=lambda k: by_l2[k])

    print(f"\nresults with l2={best}")
    internal = report("Shenzhen, cross-validated", ys, cross_validate(xs, ys, best))
    mean, std = standardise(xs)
    weight, bias = fit_logistic((xs - mean) / std, ys, best)
    external = report("Montgomery, external test", ym, scores((xm - mean) / std, weight, bias))

    # For comparison: the general reader's own screening score on the same films.
    op = reader._op
    usable = [i for i, n in enumerate(reader.pathologies) if n in SCREENING_FINDINGS and not np.isnan(op[i])]

    def general_score(x: np.ndarray) -> np.ndarray:
        probs = 1.0 / (1.0 + np.exp(-(x @ reader._weight.T + reader._bias)))
        return np.array([op_norm(p, op)[usable].max() for p in probs])

    baseline = {
        "shenzhen_auc": auc_of(ys, general_score(xs)),
        "montgomery_auc": auc_of(ym, general_score(xm)),
    }
    print(
        "\ngeneral reader on the same films: "
        f"Shenzhen AUC {baseline['shenzhen_auc']}, Montgomery AUC {baseline['montgomery_auc']}"
    )

    # Fold the standardisation into the weights, so the reader only needs w.x + b.
    final_weight = (weight / std).astype(np.float32)
    final_bias = float(bias - (weight * mean / std).sum())
    args.out.mkdir(parents=True, exist_ok=True)
    np.savez(args.out / "tb_head.npz", weight=final_weight, bias=np.float32(final_bias))
    (args.out / "metrics.json").write_text(
        json.dumps(
            {
                "trained_on": "Shenzhen (NLM ChinaSet)",
                "external_test": "Montgomery County (NLM)",
                "l2": best,
                "cross_validation_auc_by_l2": by_l2,
                "shenzhen_cross_validated": internal,
                "montgomery_external": external,
                "general_reader_baseline": baseline,
                "note": "Research and demo only; not validated for clinical use.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nwrote {args.out / 'tb_head.npz'} and metrics.json")


if __name__ == "__main__":
    main()
