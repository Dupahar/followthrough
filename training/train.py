"""Fine-tune the chest X-ray model on a manifest of confirmed films.

    python -m training.train --manifest DATA/manifest.csv --name first-run
        [--config training/configs/default.toml] [--set train.lr_trunk=3e-5]
        [--max-films 200] [--resume]

Starts from TorchXRayVision's DenseNet-121, replaces the scoring layer with
one TB output, trains that layer alone for a few epochs, then the whole
network at a lower rate. The best epoch by validation AUC is kept.

Writes to runs/NAME/: config.json, log.jsonl, best.pt, last.pt and
predictions-{val,test,external}.csv. The test set is scored once, at the
end; choose settings on the validation numbers only.

Images go through exactly the same preprocessing as the deployed reader
(followthrough.reader.preprocess), so what is trained is what is served.

Needs the training environment: see training/README.md.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import time
import tomllib
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn.functional as F
import torchxrayvision as xrv

from followthrough import calibration
from followthrough.reader import load_grayscale, preprocess
from training import manifest
from training.manifest import Film

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path(__file__).with_name("configs") / "default.toml"


# ---------------------------------------------------------------- config
def load_config(path: Path, overrides: list[str]) -> dict[str, Any]:
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    for item in overrides:
        key, _, raw = item.partition("=")
        section, _, name = key.partition(".")
        if section not in config or name not in config[section]:
            raise SystemExit(f"unknown setting {key!r}")
        try:
            config[section][name] = tomllib.loads(f"v = {raw}")["v"]
        except tomllib.TOMLDecodeError:
            config[section][name] = raw  # a bare word is a string
    return config


# ---------------------------------------------------------------- data
def cached_array(film: Film, cache: Path) -> np.ndarray:
    """The film as the reader sees it: (1, 224, 224) in [-1024, 1024]. Cached on disk."""
    stat = film.image.stat()
    key = hashlib.sha1(f"{film.image}|{stat.st_size}|{stat.st_mtime_ns}".encode(), usedforsecurity=False).hexdigest()
    path = cache / f"{key}.npy"
    if path.exists():
        return np.load(path)
    array = preprocess(load_grayscale(film.image.read_bytes())).astype(np.float16)
    cache.mkdir(parents=True, exist_ok=True)
    np.save(path, array)
    return array


def tensors(films: list[Film], cache: Path) -> tuple[torch.Tensor, torch.Tensor]:
    x = np.stack([cached_array(f, cache) for f in films]).astype(np.float32)
    y = np.array([f.label for f in films], dtype=np.float32)
    return torch.from_numpy(x), torch.from_numpy(y)


def augment(x: torch.Tensor, cfg: dict[str, float], generator: torch.Generator) -> torch.Tensor:
    """Small random rotation, shift, zoom, brightness and contrast, on the GPU."""
    n, device = x.shape[0], x.device

    def rand(scale: float) -> torch.Tensor:
        return (torch.rand(n, generator=generator, device=device) * 2 - 1) * scale

    angle = rand(cfg["rotate_degrees"]) * torch.pi / 180
    zoom = 1 + rand(cfg["scale"])
    cos, sin = torch.cos(angle) / zoom, torch.sin(angle) / zoom
    theta = torch.stack(
        [
            torch.stack([cos, -sin, rand(cfg["translate"]) * 2], 1),
            torch.stack([sin, cos, rand(cfg["translate"]) * 2], 1),
        ],
        1,
    )
    grid = F.affine_grid(theta, list(x.shape), align_corners=False)
    out = F.grid_sample(x + 1024, grid, mode="bilinear", padding_mode="zeros", align_corners=False) - 1024
    gain = (1 + rand(cfg["contrast"])).view(n, 1, 1, 1)
    shift = (rand(cfg["brightness"]) * 1024).view(n, 1, 1, 1)
    return (out * gain + shift).clamp(-1024, 1024)


# ---------------------------------------------------------------- model
class TBModel(torch.nn.Module):
    """DenseNet-121 trunk with one TB output. Mirrors the deployed reader:
    features -> ReLU -> average pool -> linear -> sigmoid."""

    def __init__(self, init: str) -> None:
        super().__init__()
        self.features = xrv.models.DenseNet(weights=init).features
        self.head = torch.nn.Linear(1024, 1)
        torch.nn.init.zeros_(self.head.weight)
        torch.nn.init.zeros_(self.head.bias)

    def set_trainable(self, unfreeze: str | None) -> None:
        """Choose which part of the trunk learns: None (frozen), "last_block" or "all".

        Frozen layers are also put in eval mode, so their batch-norm statistics
        stay as pretrained instead of drifting on small batches.
        """
        if unfreeze not in (None, "last_block", "all"):
            raise SystemExit('train.unfreeze must be "all" or "last_block"')
        last = {"denseblock4", "norm5"}
        for name, module in self.features.named_children():
            learns = unfreeze == "all" or (unfreeze == "last_block" and name in last)
            for p in module.parameters():
                p.requires_grad_(learns)
            module.train(learns)

    def pooled(self, x: torch.Tensor) -> torch.Tensor:
        return F.relu(self.features(x)).mean(dim=(2, 3))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.head(self.pooled(x)).squeeze(1)


def auc(labels: np.ndarray, scores: np.ndarray) -> float | None:
    rows = [
        calibration.Row(score=float(min(max(s, 0.0), 1.0)), positive=bool(t))
        for t, s in zip(labels, scores, strict=True)
    ]
    return calibration.auc(rows)


@torch.no_grad()
def predict(model: TBModel, x: torch.Tensor, device: torch.device, batch: int, amp: bool) -> np.ndarray:
    model.eval()
    out = []
    for i in range(0, len(x), batch):
        with torch.autocast(device.type, enabled=amp):
            out.append(torch.sigmoid(model(x[i : i + batch].to(device))).float().cpu())
    return torch.cat(out).numpy() if out else np.zeros(0, dtype=np.float32)


def write_predictions(path: Path, films: list[Film], scores: np.ndarray) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "patient_id", "label", "score", "site", "age", "prior_tb", "view"])
        for film, score in zip(films, scores, strict=True):
            age = "" if film.age is None else film.age
            writer.writerow(
                [
                    film.image.name,
                    film.patient_id,
                    film.label,
                    f"{score:.5f}",
                    film.site,
                    age,
                    int(film.prior_tb),
                    film.view,
                ]
            )


# ---------------------------------------------------------------- training
def run(
    config: dict[str, Any], manifest_path: Path, name: str, *, max_films: int | None = None, resume: bool = False
) -> dict[str, Any]:
    cfg = config["train"]
    seed = int(cfg["seed"])
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = bool(cfg["amp"]) and device.type == "cuda"
    out = ROOT / "runs" / name
    out.mkdir(parents=True, exist_ok=True)

    films = manifest.load(manifest_path)
    if max_films:  # a quick smoke run on a sample
        random.Random(seed).shuffle(films)
        films = films[:max_films]
    splits = manifest.assign_splits(
        films, holdout_sites=frozenset(config["data"]["holdout_sites"]), seed=config["data"]["split_seed"]
    )
    for part in ("train", "val"):
        labels = {f.label for f in splits[part]}
        if labels != {0, 1}:
            raise SystemExit(
                f"the {part} split needs both positive and negative films; it has {len(splits[part])} film(s)"
            )
    cache = manifest_path.parent / ".cache-224"
    print(f"device: {device}; preparing {len(films)} films (cached in {cache})")
    data = {part: tensors(group, cache) for part, group in splits.items() if group}
    x_train, y_train = data["train"]
    positives = float(y_train.sum())
    pos_weight = torch.tensor((len(y_train) - positives) / max(positives, 1.0), device=device)

    model = TBModel(config["model"]["init"]).to(device)
    optimizer = torch.optim.AdamW(
        [
            {"params": model.head.parameters(), "lr": cfg["lr_head"]},
            {"params": model.features.parameters(), "lr": cfg["lr_trunk"]},
        ],
        weight_decay=cfg["weight_decay"],
    )
    epochs, warmup, batch = int(cfg["epochs"]), int(cfg["warmup_epochs"]), int(cfg["batch_size"])
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(epochs, 1))
    scaler = torch.amp.GradScaler(device.type, enabled=amp)
    generator = torch.Generator(device=device).manual_seed(seed)
    start, best, stale = 0, {"val_auc": -1.0, "epoch": -1}, 0
    if resume and (out / "last.pt").exists():
        state = torch.load(out / "last.pt", map_location=device, weights_only=True)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        start, best, stale = state["epoch"] + 1, state["best"], state["stale"]
        print(f"resuming at epoch {start + 1}")
    (out / "config.json").write_text(
        json.dumps({**config, "manifest": str(manifest_path), "films": len(films)}, indent=2), encoding="utf-8"
    )

    for epoch in range(start, epochs):
        began = time.time()
        frozen = epoch < warmup
        model.train()
        model.set_trainable(None if frozen else cfg["unfreeze"])
        if epoch == warmup:
            stale = 0  # the trunk has just been unfrozen: give it the full patience
        order = torch.randperm(len(x_train), generator=torch.Generator().manual_seed(seed * 1000 + epoch))
        total = 0.0
        for i in range(0, len(order), batch):
            idx = order[i : i + batch]
            if len(idx) < 2:
                continue  # batch norm cannot train on a single film
            xb = augment(x_train[idx].to(device), config["augment"], generator)
            yb = y_train[idx].to(device)
            with torch.autocast(device.type, enabled=amp):
                loss = F.binary_cross_entropy_with_logits(model(xb), yb, pos_weight=pos_weight)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            total += float(loss) * len(idx)
        scheduler.step()

        val_auc = auc(data["val"][1].numpy(), predict(model, data["val"][0], device, batch * 2, amp)) or 0.0
        record = {
            "epoch": epoch + 1,
            "loss": round(total / len(order), 5),
            "val_auc": val_auc,
            "frozen_trunk": frozen,
            "seconds": round(time.time() - began, 1),
        }
        with (out / "log.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(record) + "\n")
        print(
            f"epoch {epoch + 1:3}/{epochs}  loss {record['loss']:.4f}  val AUC {val_auc:.4f}"
            f"{'  (head only)' if frozen else ''}"
        )
        if val_auc > best["val_auc"]:
            best, stale = {"val_auc": val_auc, "epoch": epoch + 1}, 0
            torch.save({"model": model.state_dict(), "config": config, "best": best}, out / "best.pt")
        else:
            stale += 1
        torch.save(
            {
                "model": model.state_dict(),
                "optimizer": optimizer.state_dict(),
                "scheduler": scheduler.state_dict(),
                "epoch": epoch,
                "best": best,
                "stale": stale,
            },
            out / "last.pt",
        )
        if stale >= int(cfg["patience"]) and epoch + 1 > warmup:
            print(f"no better validation AUC for {stale} epochs: stopping")
            break

    model.load_state_dict(torch.load(out / "best.pt", map_location=device, weights_only=True)["model"])
    summary: dict[str, Any] = {"name": name, "best_epoch": best["epoch"], "val_auc": best["val_auc"]}
    for part in ("val", "test", "external"):
        if part in data:
            scores = predict(model, data[part][0], device, batch * 2, amp)
            write_predictions(out / f"predictions-{part}.csv", splits[part], scores)
            summary[f"{part}_films"] = len(scores)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"best epoch {best['epoch']} with validation AUC {best['val_auc']:.4f}; results in {out}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--name", required=True, help="folder under runs/ for this run")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--set", action="append", default=[], metavar="section.key=value")
    parser.add_argument("--max-films", type=int)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    run(load_config(args.config, args.set), args.manifest, args.name, max_films=args.max_films, resume=args.resume)


if __name__ == "__main__":
    main()
