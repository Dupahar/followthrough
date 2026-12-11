"""The manifest: one CSV row per film, and the checks every dataset must pass.

A hospital's data arrives as image files plus a spreadsheet. Everything in
training reads the same manifest, so problems are caught once, here, before
any GPU time is spent.

Columns (header row required; extra columns are kept but ignored):

    image        path to the PNG or JPEG, relative to the manifest's folder
    patient_id   a pseudonymous ID: the same person always has the same ID
    label        confirmed result: 1/0, yes/no, positive/negative
    reference    how the result was confirmed: naat, culture, smear, clinical, radiologist
    site         hospital or clinic the film came from
    age          years (optional)
    sex          female, male or other (optional)
    prior_tb     previously treated for TB: 1/0 (optional)
    view         PA, AP or LATERAL (optional; PA assumed)

Splits are by patient and by a hash of the patient ID, so one person's films
never land on both sides of a split, and adding data later never moves an
existing patient from test into training.
"""

from __future__ import annotations

import csv
import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED = ("image", "patient_id", "label", "reference", "site")
REFERENCES = ("naat", "culture", "smear", "clinical", "radiologist")
MICROBIOLOGICAL = frozenset({"naat", "culture", "smear"})
VIEWS = ("PA", "AP", "LATERAL")
SPLITS = ("train", "val", "test")
_TRUE = {"1", "true", "yes", "y", "positive", "pos"}
_FALSE = {"0", "false", "no", "n", "negative", "neg"}
MIN_PER_CLASS = 50  # below this, test-set estimates are too wide to act on


class ManifestError(ValueError):
    """The manifest cannot be used; the message says which line and why."""


@dataclass(frozen=True)
class Film:
    image: Path
    patient_id: str
    label: int
    reference: str
    site: str
    age: int | None = None
    sex: str | None = None
    prior_tb: bool = False
    view: str = "PA"


@dataclass
class Report:
    films: int = 0
    patients: int = 0
    positives: int = 0
    by_site: dict[str, tuple[int, int]] = field(default_factory=dict)  # site -> (films, positives)
    by_reference: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _flag(value: str, *, line: int, column: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ManifestError(f"line {line}: {column} must be 1/0, yes/no or positive/negative, not {value!r}")


def load(path: Path) -> list[Film]:
    """Parse the manifest. Raises ManifestError on the first malformed row."""
    root = path.parent
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        columns = {c.strip().lower(): c for c in (reader.fieldnames or [])}
        missing = [c for c in REQUIRED if c not in columns]
        if missing:
            raise ManifestError(f"the header is missing the column(s): {', '.join(missing)}")
        films: list[Film] = []
        for number, record in enumerate(reader, start=2):

            def cell(name: str, record: dict[str, str] = record) -> str:
                return (record.get(columns[name]) or "").strip() if name in columns else ""

            image, patient = cell("image"), cell("patient_id")
            if not image or not patient:
                raise ManifestError(f"line {number}: image and patient_id are required")
            if Path(image).is_absolute() or ".." in Path(image).parts:
                raise ManifestError(f"line {number}: image must be a path inside the manifest's folder")
            reference = cell("reference").lower()
            if reference not in REFERENCES:
                raise ManifestError(f"line {number}: reference must be one of {', '.join(REFERENCES)}")
            if not cell("site"):
                raise ManifestError(f"line {number}: site is required")
            age: int | None = None
            if raw_age := cell("age"):
                if not raw_age.isdigit() or int(raw_age) > 130:
                    raise ManifestError(f"line {number}: age must be a whole number of years")
                age = int(raw_age)
            view = (cell("view") or "PA").upper()
            if view not in VIEWS:
                raise ManifestError(f"line {number}: view must be one of {', '.join(VIEWS)}")
            films.append(
                Film(
                    image=root / image,
                    patient_id=patient,
                    label=int(_flag(cell("label"), line=number, column="label")),
                    reference=reference,
                    site=cell("site"),
                    age=age,
                    sex=cell("sex").lower() or None,
                    prior_tb=_flag(cell("prior_tb"), line=number, column="prior_tb") if cell("prior_tb") else False,
                    view=view,
                )
            )
    if not films:
        raise ManifestError("the manifest has a header but no rows")
    return films


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def check(films: list[Film], *, read_images: bool = True) -> Report:
    """Everything that would waste a training run or bias its results."""
    report = Report(
        films=len(films), patients=len({f.patient_id for f in films}), positives=sum(f.label for f in films)
    )
    site_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for f in films:
        site_counts[f.site][0] += 1
        site_counts[f.site][1] += f.label
    report.by_site = {site: (n, pos) for site, (n, pos) in sorted(site_counts.items())}
    report.by_reference = dict(Counter(f.reference for f in films))

    seen_paths: set[Path] = set()
    digests: dict[str, Film] = {}
    for f in films:
        if f.image in seen_paths:
            report.errors.append(f"{f.image.name}: listed more than once")
            continue
        seen_paths.add(f.image)
        if not f.image.is_file():
            report.errors.append(f"{f.image.name}: file not found")
            continue
        if f.image.suffix.lower() in (".dcm", ".dicom"):
            report.errors.append(f"{f.image.name}: DICOM file; convert and de-identify it with prepare_dicom.py first")
            continue
        if not read_images:
            continue
        digest = _digest(f.image)
        twin = digests.get(digest)
        if twin is not None:
            # The same pixels under two patients would leak across a split.
            who = "the same patient" if twin.patient_id == f.patient_id else f"patient {twin.patient_id}"
            report.errors.append(f"{f.image.name}: identical to {twin.image.name} ({who})")
        digests[digest] = f
        try:
            from followthrough.reader import ReaderError, load_grayscale

            load_grayscale(f.image.read_bytes())
        except ReaderError as exc:
            report.errors.append(f"{f.image.name}: {exc}")

    labels_by_patient: dict[str, set[str]] = defaultdict(set)
    for f in films:
        labels_by_patient[f.patient_id].add(f.site)
    crossing = [p for p, sites in labels_by_patient.items() if len(sites) > 1]
    if crossing:
        report.warnings.append(
            f"{len(crossing)} patient ID(s) appear at more than one site: check IDs are unique across sites"
        )
    negatives = report.films - report.positives
    if min(report.positives, negatives) < MIN_PER_CLASS:
        report.warnings.append(
            f"only {report.positives} positive and {negatives} negative films: "
            f"aim for at least {MIN_PER_CLASS} of each before trusting any result"
        )
    weak = sum(1 for f in films if f.reference not in MICROBIOLOGICAL)
    if weak:
        report.warnings.append(
            f"{weak} film(s) are labelled by clinical or radiologist opinion, not a lab test: "
            "a model trained on them learns to agree with the reader, not with the disease"
        )
    for site, (n, pos) in report.by_site.items():
        if pos in (0, n):
            report.warnings.append(
                f"site {site!r} has only {'positive' if pos else 'negative'} films: "
                "the model can learn to recognise the site instead of the disease"
            )
    return report


def split_of(patient_id: str, *, seed: str = "followthrough-v1", val: float = 0.15, test: float = 0.15) -> str:
    """Train, val or test for a patient: fixed by a hash, so it never changes."""
    bucket = int(hashlib.sha256(f"{seed}|{patient_id}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    if bucket < test:
        return "test"
    return "val" if bucket < test + val else "train"


def assign_splits(
    films: list[Film], *, holdout_sites: frozenset[str] = frozenset(), seed: str = "followthrough-v1"
) -> dict[str, list[Film]]:
    """Group films into train/val/test by patient; whole held-out sites go to ``external``."""
    out: dict[str, list[Film]] = {name: [] for name in (*SPLITS, "external")}
    for f in films:
        out["external" if f.site in holdout_sites else split_of(f.patient_id, seed=seed)].append(f)
    return out
