from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from followthrough.pipeline import parse_upload_key
from followthrough.reader import ReaderError, load_grayscale, op_norm, preprocess, quality_check
from followthrough.storage import LocalStorage, check_key

MODEL_DIR = Path(__file__).resolve().parents[1] / "build" / "model"


def png(arr: np.ndarray, mode=None) -> bytes:
    buf = BytesIO()
    Image.fromarray(arr, mode=mode).save(buf, "PNG")
    return buf.getvalue()


def test_preprocess_shape_and_range():
    x = preprocess(png(np.full((300, 500), 255, dtype=np.uint8)))
    assert x.shape == (1, 224, 224) and x.dtype == np.float32
    assert np.allclose(x, 1024.0)


def test_sixteen_bit_images_are_scaled():
    gray = load_grayscale(png(np.full((300, 300), 65535, dtype=np.uint16)))
    assert np.isclose(gray.max(), 1.0)


def test_not_an_image():
    with pytest.raises(ReaderError):
        load_grayscale(b"not an image")


def test_quality_check():
    rng = np.random.default_rng(0)
    good = rng.normal(0.5, 0.2, (512, 512)).clip(0, 1)
    assert quality_check(good) == (True, [])
    ok, reasons = quality_check(np.zeros((100, 400)))
    assert not ok and len(reasons) >= 3


def test_op_norm_maps_threshold_to_half():
    probs = np.array([0.2, 0.2, 0.9, 0.3], dtype=np.float32)
    ops = np.array([0.2, 0.4, 0.6, np.nan], dtype=np.float32)
    out = op_norm(probs, ops)
    assert out[0] == pytest.approx(0.5)
    assert out[1] < 0.5 < out[2]
    assert out[3] == 0.5  # unknown operating point


def test_upload_keys():
    assert parse_upload_key("uploads/3/17/abc_DEF-1.png") == (3, 17, "abc_DEF-1")
    for bad in ("uploads/3/17/../x.png", "heatmaps/3/17/a.png", "uploads/a/1/x.png", "/etc/passwd"):
        with pytest.raises(ValueError):
            parse_upload_key(bad)


def test_local_storage_rejects_escape(tmp_path):
    store = LocalStorage(tmp_path)
    with pytest.raises(ValueError):
        store.put("../outside.png", b"x", "image/png")
    with pytest.raises(ValueError):
        check_key("uploads/1/2/..")


@pytest.mark.skipif(not (MODEL_DIR / "trunk.onnx").exists(), reason="run tools/export_model.py first")
def test_reader_on_noise_image_returns_scores():
    from followthrough.reader import SCREENING_FINDINGS, Reader

    rng = np.random.default_rng(3)
    result = Reader(MODEL_DIR).read(png(rng.normal(120, 40, (512, 512)).clip(0, 255).astype(np.uint8)))
    assert result.quality_ok and 0 <= result.score <= 1
    assert result.top_finding in SCREENING_FINDINGS
    assert set(result.findings) <= set(SCREENING_FINDINGS)
    assert result.heatmap_png.startswith(b"\x89PNG")
