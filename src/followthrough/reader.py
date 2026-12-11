"""A demo AI reader: TorchXRayVision DenseNet-121 run with ONNX Runtime.

This model predicts general chest X-ray findings. It was NOT trained or
validated for TB, so its score is a general "abnormal lung findings" score,
labelled as such everywhere. The product is reader-agnostic: a site would
plug in a TB-validated reader (for example DeepCXR or qXR) instead, under its
own source name and its own calibrated threshold.

Needs numpy, Pillow and onnxruntime (the ``reader`` extra), plus the files
written by tools/export_model.py.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

SIZE = 224

# Findings that can appear in TB and other lung disease. Their highest
# operating-point-normalised value is the screening score (0.5 = the model's
# own operating point for that finding).
SCREENING_FINDINGS = (
    "Consolidation",
    "Infiltration",
    "Lung Opacity",
    "Fibrosis",
    "Effusion",
    "Pleural_Thickening",
    "Nodule",
    "Mass",
    "Lung Lesion",
    "Pneumonia",
)

MIN_SIDE = 256
MIN_STD = 20.0


class ReaderError(ValueError):
    """The input could not be read as an image."""


def load_grayscale(data: bytes) -> np.ndarray:
    """Decode PNG or JPEG bytes to a float array scaled to 0..1."""
    try:
        img = Image.open(BytesIO(data))
        img.load()
    except Exception as exc:  # Pillow raises several types
        raise ReaderError(f"not a readable image: {exc}") from None
    if img.mode in ("I;16", "I;16B", "I;16L", "I"):
        arr = np.asarray(img, dtype=np.float32)
        top = 65535.0 if float(np.max(arr)) > 255 else 255.0
        clipped: np.ndarray = np.clip(arr / top, 0, 1)
        return clipped
    return np.asarray(img.convert("L"), dtype=np.float32) / 255.0


def quality_check(gray: np.ndarray) -> tuple[bool, list[str]]:
    """Basic checks only: size, aspect ratio, exposure and contrast.

    These catch unusable uploads, not subtle film-quality problems.
    """
    reasons: list[str] = []
    h, w = gray.shape
    if min(h, w) < MIN_SIDE:
        reasons.append(f"image too small ({w}x{h}); need at least {MIN_SIDE}px on each side")
    if not 0.6 <= w / h <= 1.6:
        reasons.append("unusual aspect ratio for a chest film")
    pixels = gray * 255.0
    if pixels.std() < MIN_STD:
        reasons.append("very low contrast")
    mean = pixels.mean()
    if mean < 20 or mean > 235:
        reasons.append("image is almost entirely dark or white")
    return (not reasons), reasons


def _center_crop(gray: np.ndarray) -> np.ndarray:
    h, w = gray.shape
    side = min(h, w)
    top, left = h // 2 - side // 2, w // 2 - side // 2
    return gray[top : top + side, left : left + side]


def preprocess(data: bytes | np.ndarray) -> np.ndarray:
    """Return a (1, 224, 224) float32 array in TorchXRayVision's [-1024, 1024] range."""
    gray = load_grayscale(data) if isinstance(data, bytes) else data
    square = _center_crop(gray)
    resized = Image.fromarray(square.astype(np.float32), mode="F").resize((SIZE, SIZE), Image.Resampling.BILINEAR)
    arr = np.asarray(resized, dtype=np.float32)
    return (arr * 2048.0 - 1024.0)[None, :, :].astype(np.float32)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def op_norm(probs: np.ndarray, op_threshs: np.ndarray) -> np.ndarray:
    """Map each probability so the model's operating point becomes 0.5 (as TorchXRayVision does)."""
    out = np.full_like(probs, 0.5)
    valid = ~np.isnan(op_threshs)
    below = valid & (probs < op_threshs)
    above = valid & ~(probs < op_threshs)
    out[below] = probs[below] / (op_threshs[below] * 2)
    out[above] = 1.0 - (1.0 - probs[above]) / ((1.0 - op_threshs[above]) * 2)
    return out


@dataclass
class ReaderResult:
    source: str
    model_version: str
    quality_ok: bool
    quality_reasons: list[str]
    score: float | None
    top_finding: str | None
    findings: dict[str, float] = field(default_factory=dict)
    heatmap_png: bytes | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "model_version": self.model_version,
            "quality_ok": self.quality_ok,
            "quality_reasons": self.quality_reasons,
            "score": self.score,
            "top_finding": self.top_finding,
            "findings": self.findings,
        }


class Reader:
    def __init__(self, model_dir: str | Path) -> None:
        import onnxruntime as ort  # imported lazily: only the reader needs it

        model_dir = Path(model_dir)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 0
        self._session = ort.InferenceSession(str(model_dir / "trunk.onnx"), options, providers=["CPUExecutionProvider"])
        head = np.load(model_dir / "head.npz")
        self._weight = head["weight"]  # (n_classes, 1024)
        self._bias = head["bias"]
        self._op = head["op_threshs"]
        meta = json.loads((model_dir / "model.json").read_text())
        self.source: str = meta["source"]
        self.model_version: str = meta["model_version"]
        self.pathologies: list[str] = meta["pathologies"]
        # A fine-tuned model names its own screening outputs (for example just
        # "Tuberculosis"); the general model uses the list above.
        wanted = tuple(meta.get("screening_findings", SCREENING_FINDINGS))
        self._usable = [i for i, name in enumerate(self.pathologies) if name in wanted and not np.isnan(self._op[i])]
        if not self._usable:
            raise ValueError(f"model in {model_dir} has no usable screening findings")

    def predict_array(self, x: np.ndarray) -> dict[str, Any]:
        features = self._session.run(None, {"image": x[None].astype(np.float32)})[0][0]  # (1024, 7, 7)
        pooled = features.reshape(features.shape[0], -1).mean(axis=1)
        logits = self._weight @ pooled + self._bias
        probs = _sigmoid(logits)
        return {"features": features, "probs": probs, "normalised": op_norm(probs, self._op)}

    def _heatmap(self, x: np.ndarray, features: np.ndarray, class_index: int) -> bytes:
        cam = np.tensordot(self._weight[class_index], features, axes=(0, 0))  # (7, 7)
        cam = np.maximum(cam, 0)
        cam = cam / cam.max() if cam.max() > 0 else cam
        cam_img = Image.fromarray((cam * 255).astype(np.uint8)).resize((SIZE, SIZE), Image.Resampling.BILINEAR)
        heat = np.asarray(cam_img, dtype=np.float32) / 255.0
        base = np.clip((x[0] + 1024.0) / 2048.0, 0, 1)
        rgb = np.stack([base, base, base], axis=-1)
        alpha = 0.55 * heat[..., None]
        red = np.array([1.0, 0.15, 0.0])
        blended = (1 - alpha) * rgb + alpha * red
        out = Image.fromarray((blended * 255).astype(np.uint8), mode="RGB").resize(
            (448, 448), Image.Resampling.BILINEAR
        )
        buf = BytesIO()
        out.save(buf, "PNG", optimize=True)
        return buf.getvalue()

    def read(self, data: bytes) -> ReaderResult:
        gray = load_grayscale(data)
        ok, reasons = quality_check(gray)
        if not ok:
            return ReaderResult(self.source, self.model_version, False, reasons, None, None)
        x = preprocess(gray)
        out = self.predict_array(x)
        normalised = out["normalised"]
        findings = {self.pathologies[i]: round(float(normalised[i]), 4) for i in self._usable}
        top = max(self._usable, key=lambda i: normalised[i])
        return ReaderResult(
            source=self.source,
            model_version=self.model_version,
            quality_ok=True,
            quality_reasons=[],
            score=round(float(normalised[top]), 4),
            top_finding=self.pathologies[top],
            findings=findings,
            heatmap_png=self._heatmap(x, out["features"], top),
        )
