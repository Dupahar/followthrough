"""Turn DICOM films into de-identified PNGs: pixels only, nothing else.

    python -m training.prepare_dicom IN_DIR OUT_DIR

DICOM headers carry the patient's name, ID, birth date and the hospital's
details. This writes each film as a 16-bit greyscale PNG with a random file
name and no metadata, and a ``mapping.csv`` (original file -> new name) that
must STAY AT THE HOSPITAL: with it the films can be re-identified.

It cannot see text burned into the image itself (a name printed on the
film). Look at a sample before the data leaves the hospital.

Needs: pip install pydicom
"""

from __future__ import annotations

import argparse
import csv
import secrets
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def to_array(dataset: object) -> np.ndarray:
    """Pixels as 16-bit greyscale, dark-air convention (bone bright), full range."""
    pixels = np.asarray(dataset.pixel_array, dtype=np.float64)  # type: ignore[attr-defined]
    if pixels.ndim != 2:
        raise ValueError(f"expected one greyscale frame, got shape {pixels.shape}")
    slope = float(getattr(dataset, "RescaleSlope", 1) or 1)
    intercept = float(getattr(dataset, "RescaleIntercept", 0) or 0)
    pixels = pixels * slope + intercept
    low, high = np.percentile(pixels, (0.5, 99.5))  # ignore stray extreme pixels
    if high <= low:
        raise ValueError("image has no contrast")
    scaled = np.clip((pixels - low) / (high - low), 0, 1)
    if str(getattr(dataset, "PhotometricInterpretation", "")).upper() == "MONOCHROME1":
        scaled = 1.0 - scaled  # stored inverted: flip so bone is bright
    return (scaled * 65535).astype(np.uint16)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args(argv)
    try:
        import pydicom
    except ImportError:
        print("pydicom is not installed: pip install pydicom")
        return 1

    args.target.mkdir(parents=True, exist_ok=True)
    mapping = args.target / "mapping.csv"
    done = failed = 0
    with mapping.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["original", "image"])
        for path in sorted(p for p in args.source.rglob("*") if p.is_file()):
            try:
                dataset = pydicom.dcmread(path)
                name = f"{secrets.token_hex(8)}.png"
                Image.fromarray(to_array(dataset)).save(args.target / name)  # PNG carries no DICOM tags
            except Exception as exc:  # any unreadable file is reported and skipped
                print(f"skipped {path.name}: {exc}")
                failed += 1
                continue
            writer.writerow([str(path.relative_to(args.source)), name])
            done += 1
    print(f"{done} film(s) written to {args.target}, {failed} skipped")
    print(f"KEEP {mapping} AT THE HOSPITAL: it links the new names back to the originals.")
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
