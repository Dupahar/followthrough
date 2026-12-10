"""Export TorchXRayVision densenet121-res224-all to ONNX for the AWS reader.

Only the convolutional trunk goes into ONNX; the final linear layer, sigmoid
and operating-point normalisation are done in numpy by followthrough.reader,
which also lets it compute an exact class activation map (CAM) without
gradients.

Needs torch and torchxrayvision (dev machine only):
    python tools/export_model.py [output-dir] [--check image.png]

Model weights: Apache-2.0 (TorchXRayVision model card). Cite Cohen et al.,
"TorchXRayVision: A library of chest X-ray datasets and models", MIDL 2022.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
import torchxrayvision as xrv

WEIGHTS = "densenet121-res224-all"


class Trunk(torch.nn.Module):
    def __init__(self, model: torch.nn.Module) -> None:
        super().__init__()
        self.features = model.features

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        return F.relu(self.features(image))  # (1, 1024, 7, 7)


def export(out_dir: Path) -> xrv.models.DenseNet:
    out_dir.mkdir(parents=True, exist_ok=True)
    model = xrv.models.DenseNet(weights=WEIGHTS).eval()
    dummy = torch.zeros(1, 1, 224, 224)
    torch.onnx.export(
        Trunk(model).eval(),  # eval: BatchNorm must use its running statistics
        dummy,
        out_dir / "trunk.onnx",
        input_names=["image"],
        output_names=["features"],
        opset_version=17,
        dynamo=False,
    )
    op = model.op_threshs.detach().numpy() if model.op_threshs is not None else np.full(len(model.pathologies), np.nan)
    np.savez(
        out_dir / "head.npz",
        weight=model.classifier.weight.detach().numpy().astype(np.float32),
        bias=model.classifier.bias.detach().numpy().astype(np.float32),
        op_threshs=op.astype(np.float32),
    )
    (out_dir / "model.json").write_text(
        json.dumps(
            {
                "source": "xrv-densenet121-res224-all",
                "model_version": f"torchxrayvision-{xrv.__version__}/{WEIGHTS}",
                "pathologies": list(model.pathologies),
                "licence": "Apache-2.0 (weights and library)",
                "note": "General chest X-ray findings model. Not trained or validated for TB.",
            },
            indent=2,
        )
    )
    return model


def check(model, out_dir: Path, image_path: Path | None) -> None:
    from followthrough.reader import Reader, preprocess

    if image_path is not None:
        data = image_path.read_bytes()
    else:
        rng = np.random.default_rng(0)
        from io import BytesIO

        from PIL import Image

        buf = BytesIO()
        Image.fromarray(rng.integers(0, 255, (600, 500), dtype=np.uint8)).save(buf, "PNG")
        data = buf.getvalue()

    x = preprocess(data)
    with torch.no_grad():
        expected = model(torch.from_numpy(x[None])).numpy()[0]
    got = Reader(out_dir).predict_array(x)
    diff = np.nanmax(np.abs(np.asarray(got["normalised"]) - expected))
    print(f"max difference torch vs onnx+numpy: {diff:.2e}")
    if diff > 1e-3:
        raise SystemExit("exported model does not match torch output")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir", nargs="?", default="build/model")
    parser.add_argument("--check", type=Path, default=None, help="optional chest X-ray image to compare on")
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    model = export(out_dir)
    check(model, out_dir, args.check)
    print(f"exported to {out_dir.resolve()}")


if __name__ == "__main__":
    main()
