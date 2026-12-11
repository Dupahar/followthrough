"""Package a trained run for the deployed reader.

    python -m training.export --run runs/NAME --out build/model-tb [--check film.png]

Writes the same three files the reader loads (trunk.onnx, head.npz,
model.json), so a fine-tuned model drops into the existing AWS reader with
no code change: point FOLLOWTHROUGH_MODEL_DIR (or build/model) at the folder.

The source name is new ("ft-tb-NAME"), so the site must calibrate and save a
threshold for it before any result is accepted: scores from a different
model are not comparable with the old ones.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from training.train import TBModel


class Trunk(torch.nn.Module):
    def __init__(self, model: TBModel) -> None:
        super().__init__()
        self.features = model.features

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        return F.relu(self.features(image))  # (1, 1024, 7, 7)


def export(run: Path, out: Path) -> TBModel:
    state = torch.load(run / "best.pt", map_location="cpu", weights_only=True)
    model = TBModel(state["config"]["model"]["init"])
    model.load_state_dict(state["model"])
    model.eval()
    out.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        Trunk(model).eval(),
        torch.zeros(1, 1, 224, 224),
        out / "trunk.onnx",
        input_names=["image"],
        output_names=["features"],
        opset_version=17,
        dynamo=False,
    )
    np.savez(
        out / "head.npz",
        weight=model.head.weight.detach().numpy().astype(np.float32),  # (1, 1024)
        bias=model.head.bias.detach().numpy().astype(np.float32),
        # 0.5 keeps the score equal to the model's probability (no re-mapping).
        op_threshs=np.array([0.5], dtype=np.float32),
    )
    (out / "model.json").write_text(
        json.dumps(
            {
                "source": f"ft-tb-{run.name}",
                "model_version": f"densenet121-finetuned/{run.name}/epoch-{state['best']['epoch']}",
                "pathologies": ["Tuberculosis"],
                "screening_findings": ["Tuberculosis"],
                "validation_auc": state["best"]["val_auc"],
                "input": {"size": 224, "range": [-1024, 1024], "channels": 1},
                "note": "Fine-tuned for research. Not validated for clinical use until evaluated on the target site.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return model


def check(model: TBModel, out: Path, image: Path) -> None:
    """The packaged model must give the same score as PyTorch on a real film."""
    from followthrough.reader import Reader, load_grayscale, preprocess

    x = preprocess(load_grayscale(image.read_bytes()))
    with torch.no_grad():
        expected = float(torch.sigmoid(model(torch.from_numpy(x[None]))))
    got = Reader(out).read(image.read_bytes())
    if got.score is None:
        print(f"the reader rejected the film on quality: {got.quality_reasons}")
        return
    print(f"PyTorch {expected:.4f}  packaged reader {got.score:.4f}  difference {abs(expected - got.score):.1e}")
    if abs(expected - got.score) > 2e-3:
        raise SystemExit("the packaged model does not match PyTorch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", type=Path, help="a film to compare PyTorch and the packaged model on")
    args = parser.parse_args()
    model = export(args.run, args.out)
    print(f"wrote {args.out}")
    if args.check:
        check(model, args.out, args.check)


if __name__ == "__main__":
    main()
