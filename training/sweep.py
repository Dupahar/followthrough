"""Try several training settings and rank them by validation AUC.

    python -m training.sweep --manifest DATA/manifest.csv --name sweep1 --trials 12

Random search over the settings that matter most for fine-tuning (learning
rates, weight decay, warm-up, augmentation strength). Each trial is a normal
run under runs/NAME-tNN, so any of them can be exported.

Only validation AUC is used to rank. Do not pick a trial by its test
numbers: that turns the test set into a second validation set.
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path
from typing import Any

from training.train import DEFAULT_CONFIG, ROOT, load_config, run

# Log-uniform ranges for rates; choices for the rest.
SPACE: dict[str, Any] = {
    "train.lr_trunk": ("log", 1e-5, 3e-4),
    "train.lr_head": ("log", 3e-3, 3e-2),
    "train.weight_decay": ("log", 1e-5, 1e-2),
    "train.warmup_epochs": ("choice", [1, 2, 4]),
    "train.batch_size": ("choice", [16, 32]),
    "augment.rotate_degrees": ("choice", [4.0, 8.0, 12.0]),
    "augment.contrast": ("choice", [0.05, 0.15, 0.25]),
}


def sample(rng: random.Random) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, (kind, *args) in SPACE.items():
        if kind == "log":
            low, high = args
            out[key] = float(f"{low * (high / low) ** rng.random():.3g}")
        else:
            out[key] = rng.choice(args[0])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--trials", type=int, default=12)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--set", action="append", default=[], help="fixed settings for every trial")
    parser.add_argument("--max-films", type=int)
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    results = []
    table = ROOT / "runs" / f"{args.name}-sweep.csv"
    for trial in range(args.trials):
        settings = sample(rng)
        overrides = [*args.set, *(f"{k}={v}" for k, v in settings.items())]
        name = f"{args.name}-t{trial:02d}"
        print(f"\n=== trial {trial + 1}/{args.trials}: {settings}")
        summary = run(load_config(args.config, overrides), args.manifest, name, max_films=args.max_films)
        results.append({"run": name, "val_auc": summary["val_auc"], "best_epoch": summary["best_epoch"], **settings})
        results.sort(key=lambda r: -r["val_auc"])
        with table.open(
            "w", newline="", encoding="utf-8"
        ) as f:  # rewritten after every trial, so a crash loses nothing
            writer = csv.DictWriter(f, fieldnames=list(results[0]))
            writer.writeheader()
            writer.writerows(results)
    print(f"\nbest: {results[0]['run']} with validation AUC {results[0]['val_auc']:.4f}; table in {table}")


if __name__ == "__main__":
    main()
