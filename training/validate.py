"""Check a dataset before training.

    python -m training.validate path/to/manifest.csv [--holdout-site NAME] [--fast]

Prints what is in the data, every problem found, and the split sizes.
Exit code 1 if anything must be fixed first.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from training import manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--holdout-site", action="append", default=[], help="keep this whole site out of training")
    parser.add_argument("--fast", action="store_true", help="skip opening and hashing every image")
    args = parser.parse_args(argv)

    try:
        films = manifest.load(args.manifest)
    except manifest.ManifestError as exc:
        print(f"ERROR  {exc}")
        return 1
    report = manifest.check(films, read_images=not args.fast)
    print(f"{report.films} films from {report.patients} patients; {report.positives} confirmed positive")
    for site, (n, pos) in report.by_site.items():
        print(f"  site {site}: {n} films, {pos} positive")
    print("  confirmed by: " + ", ".join(f"{k} {v}" for k, v in sorted(report.by_reference.items())))
    for name, group in manifest.assign_splits(films, holdout_sites=frozenset(args.holdout_site)).items():
        if group:
            print(f"  {name:8} {len(group):6} films, {sum(f.label for f in group)} positive")
    for warning in report.warnings:
        print(f"WARNING  {warning}")
    for error in report.errors[:50]:
        print(f"ERROR  {error}")
    if len(report.errors) > 50:
        print(f"... and {len(report.errors) - 50} more errors")
    print("ready to train" if report.ok else f"{len(report.errors)} error(s) to fix before training")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
