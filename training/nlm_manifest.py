"""Write a manifest for the public NLM TB datasets (Montgomery, Shenzhen).

    python -m training.nlm_manifest FOLDER --site "Montgomery"

FOLDER holds ``CXR_png/`` and ``ClinicalReadings/`` as in the NLM download.
File names end ``_0`` (normal) or ``_1`` (TB); each reading file gives sex
and age. One film per person, so the file stem is the patient code. The
labels come from clinical records, hence ``reference = clinical``.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path


def rows(folder: Path, site: str) -> list[list[object]]:
    out: list[list[object]] = []
    for image in sorted((folder / "CXR_png").glob("*.png")):
        if image.name.startswith("."):
            continue
        stem = image.stem
        if not stem.endswith(("_0", "_1")):
            continue
        age, sex = "", ""
        reading = folder / "ClinicalReadings" / f"{stem}.txt"
        if reading.exists():
            text = reading.read_text(encoding="utf-8", errors="replace")
            if match := re.search(r"(\d{1,3})\s*(?:Y|yr|yrs|years)", text, re.I):
                age = str(int(match.group(1))) if int(match.group(1)) <= 130 else ""
            if re.search(r"\bfemale\b|Sex:\s*F", text, re.I):
                sex = "female"
            elif re.search(r"\bmale\b|Sex:\s*M", text, re.I):
                sex = "male"
        out.append([f"CXR_png/{image.name}", stem, stem[-1], "clinical", site, age, sex, "", "PA"])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--site", required=True)
    args = parser.parse_args()
    data = rows(args.folder, args.site)
    path = args.folder / "manifest.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "patient_id", "label", "reference", "site", "age", "sex", "prior_tb", "view"])
        writer.writerows(data)
    print(f"wrote {path}: {len(data)} films, {sum(r[2] == '1' for r in data)} TB")


if __name__ == "__main__":
    main()
