"""Training data checks, splits and evaluation (no GPU or PyTorch needed)."""

from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from training import evaluate, manifest, validate

HEADER = "image,patient_id,label,reference,site,age,sex,prior_tb,view\n"


def _png(seed: int) -> bytes:
    rng = np.random.default_rng(seed)
    buf = BytesIO()
    Image.fromarray(rng.integers(0, 255, (300, 300), dtype=np.uint8)).save(buf, "PNG")
    return buf.getvalue()


def _dataset(tmp_path, rows: list[str], images: dict[str, bytes] | None = None):
    for name, data in (images or {}).items():
        (tmp_path / name).write_bytes(data)
    path = tmp_path / "manifest.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_manifest_loads_and_normalises(tmp_path):
    path = _dataset(tmp_path, ["a.png,P1,yes,NAAT,Site A,64,Female,1,ap", "b.png,P2,0,culture,Site A,,,,"])
    first, second = manifest.load(path)
    assert (first.label, first.reference, first.age, first.sex, first.prior_tb, first.view) == (
        1,
        "naat",
        64,
        "female",
        True,
        "AP",
    )
    assert (second.label, second.age, second.prior_tb, second.view) == (0, None, False, "PA")


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("a.png,P1,maybe,naat,S,,,,", "line 2: label"),
        ("a.png,P1,1,guess,S,,,,", "line 2: reference"),
        ("a.png,P1,1,naat,,,,,", "line 2: site"),
        ("../a.png,P1,1,naat,S,,,,", "inside the manifest's folder"),
        ("a.png,,1,naat,S,,,,", "patient_id are required"),
        ("a.png,P1,1,naat,S,abc,,,", "line 2: age"),
    ],
)
def test_manifest_rejects_bad_rows_with_the_line(tmp_path, row, message):
    with pytest.raises(manifest.ManifestError, match=message):
        manifest.load(_dataset(tmp_path, [row]))


def test_manifest_needs_the_required_columns(tmp_path):
    path = tmp_path / "manifest.csv"
    path.write_text("image,label\na.png,1\n", encoding="utf-8")
    with pytest.raises(manifest.ManifestError, match="patient_id, reference, site"):
        manifest.load(path)


def test_check_finds_missing_duplicate_and_unreadable_films(tmp_path):
    same = _png(1)
    path = _dataset(
        tmp_path,
        [
            "a.png,P1,1,naat,S,,,,",
            "copy.png,P2,0,naat,S,,,,",  # same pixels as a.png under another patient
            "gone.png,P3,0,naat,S,,,,",
            "broken.png,P4,0,radiologist,S,,,,",
            "scan.dcm,P5,1,naat,S,,,,",
        ],
        {"a.png": same, "copy.png": same, "broken.png": b"not an image", "scan.dcm": b"DICM"},
    )
    report = manifest.check(manifest.load(path))
    text = "\n".join(report.errors)
    assert not report.ok
    assert "copy.png: identical to a.png (patient P1)" in text
    assert "gone.png: file not found" in text
    assert "broken.png: not a readable image" in text
    assert "scan.dcm: DICOM file" in text
    assert any("not a lab test" in w for w in report.warnings)
    assert any("aim for at least" in w for w in report.warnings)


def test_check_warns_when_a_site_has_one_class_only(tmp_path):
    rows = [f"{i}.png,P{i},1,naat,TB hospital,,,," for i in range(3)] + [
        f"n{i}.png,N{i},0,naat,Clinic,,,," for i in range(3)
    ]
    report = manifest.check(manifest.load(_dataset(tmp_path, rows)), read_images=False)
    assert sum("recognise the site" in w for w in report.warnings) == 2


def test_splits_keep_a_patient_together_and_never_move(tmp_path):
    rows = [f"{p}-{k}.png,P{p},{p % 2},naat,S,,,," for p in range(400) for k in range(2)]
    films = manifest.load(_dataset(tmp_path, rows))
    splits = manifest.assign_splits(films)
    where = {}
    for name, group in splits.items():
        for film in group:
            assert where.setdefault(film.patient_id, name) == name  # both films of a patient in one split
    sizes = {name: len(group) / len(films) for name, group in splits.items()}
    assert 0.6 < sizes["train"] < 0.8 and 0.08 < sizes["val"] < 0.22 and 0.08 < sizes["test"] < 0.22
    # Adding new patients later does not move anyone already assigned.
    more = manifest.load(_dataset(tmp_path, [*rows, *(f"new{i}.png,NEW{i},1,naat,S,,,," for i in range(50))]))
    again = {f.patient_id: name for name, group in manifest.assign_splits(more).items() for f in group}
    assert all(again[p] == name for p, name in where.items())


def test_holdout_site_is_kept_out_of_training(tmp_path):
    rows = [f"a{i}.png,A{i},{i % 2},naat,Site A,,,," for i in range(40)] + [
        f"b{i}.png,B{i},{i % 2},naat,Site B,,,," for i in range(10)
    ]
    splits = manifest.assign_splits(manifest.load(_dataset(tmp_path, rows)), holdout_sites=frozenset({"Site B"}))
    assert len(splits["external"]) == 10 and all(f.site == "Site A" for part in manifest.SPLITS for f in splits[part])


def test_validate_command_reports_and_fails_on_errors(tmp_path, capsys):
    good = _dataset(tmp_path, ["a.png,P1,1,naat,S,,,,", "b.png,P2,0,naat,S,,,,"], {"a.png": _png(1), "b.png": _png(2)})
    assert validate.main([str(good)]) == 0
    assert "ready to train" in capsys.readouterr().out
    bad = _dataset(tmp_path, ["a.png,P1,1,naat,S,,,,", "missing.png,P2,0,naat,S,,,,"])
    assert validate.main([str(bad)]) == 1
    assert "missing.png: file not found" in capsys.readouterr().out


def test_evaluate_reports_groups_at_the_overall_threshold(tmp_path):
    rng = np.random.default_rng(3)
    lines = ["image,patient_id,label,score,site,age,prior_tb,view"]
    for i in range(600):
        label = int(rng.random() < 0.3)
        site = "A" if i % 2 else "B"
        age = int(rng.integers(18, 85))
        # The model is deliberately worse for older people.
        spread = 0.25 if age >= 60 else 0.12
        score = float(np.clip((0.7 if label else 0.3) + rng.normal(0, spread), 0, 1))
        lines.append(f"{i}.png,P{i},{label},{score:.4f},{site},{age},{int(rng.random() < 0.1)},PA")
    path = tmp_path / "predictions-test.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = evaluate.evaluate(evaluate.read_predictions(path))
    assert report["all"]["sensitivity"] >= 0.9
    assert set(report) >= {"all", "age_60_plus", "site:A", "site:B"}
    assert report["age_60_plus"]["threshold"] == report["all"]["threshold"]
    assert report["age_60_plus"]["auc"] < report["all"]["auc"]  # the weak group is visible, not averaged away
    assert evaluate.main([str(path)]) == 0 and path.with_suffix(".metrics.json").exists()


def test_reader_accepts_a_single_tb_output(tmp_path):
    # A fine-tuned model names its own screening output in model.json.
    pytest.importorskip("onnxruntime")
    from pathlib import Path

    general = Path(__file__).resolve().parents[1] / "build" / "model"
    if not (general / "trunk.onnx").exists():
        pytest.skip("run tools/export_model.py first")
    import json
    import shutil

    from followthrough.reader import Reader

    shutil.copy(general / "trunk.onnx", tmp_path / "trunk.onnx")
    np.savez(
        tmp_path / "head.npz",
        weight=np.zeros((1, 1024), np.float32),
        bias=np.array([0.0], np.float32),
        op_threshs=np.array([0.5], np.float32),
    )
    meta = {
        "source": "ft-tb-test",
        "model_version": "t",
        "pathologies": ["Tuberculosis"],
        "screening_findings": ["Tuberculosis"],
    }
    (tmp_path / "model.json").write_text(json.dumps(meta), encoding="utf-8")
    result = Reader(tmp_path).read(_film())
    assert result.top_finding == "Tuberculosis" and result.score == 0.5  # zero weights -> probability 0.5


def _film() -> bytes:
    rng = np.random.default_rng(1)
    buf = BytesIO()
    Image.fromarray(rng.normal(128, 50, (600, 600)).clip(0, 255).astype(np.uint8)).save(buf, "PNG")
    return buf.getvalue()
