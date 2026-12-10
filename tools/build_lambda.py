"""Build the two Lambda packages (arm64, Python 3.13) without Docker.

    python tools/build_lambda.py

Writes build/lambda/api and build/lambda/reader. Linux wheels are fetched
with pip's --platform options, so this works from Windows or macOS too.
boto3 is not bundled: the Lambda runtime provides it.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "lambda"
MODEL = ROOT / "build" / "model"
RDS_CA_URL = "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem"

PLATFORM = [
    "--platform",
    "manylinux2014_aarch64",
    "--platform",
    "manylinux_2_17_aarch64",
    "--platform",
    "manylinux_2_28_aarch64",
    "--implementation",
    "cp",
    "--python-version",
    "3.13",
    "--only-binary=:all:",
]

# Exact pins, so the deployed code runs on the versions the tests ran on.
# Installed with --no-deps: each file lists the complete set. onnxruntime's
# declared extras (sympy, protobuf, ...) are not needed to run a model.
API_REQS = ROOT / "requirements" / "lambda-api.txt"
READER_REQS = ROOT / "requirements" / "lambda-reader.txt"


def pip_install(target: Path, requirements: Path) -> None:
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--target", str(target), *PLATFORM]
    subprocess.run([*cmd, "-r", str(requirements)], check=True)


def copy_source(target: Path) -> None:
    shutil.copytree(
        ROOT / "src" / "followthrough",
        target / "followthrough",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        dirs_exist_ok=True,
    )


def prune(target: Path) -> None:
    for pattern in ("**/__pycache__", "**/tests", "**/*.pyi"):
        for path in target.glob(pattern):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            elif path.is_file():
                path.unlink()


def size_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def build_api() -> Path:
    target = BUILD / "api"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    pip_install(target, API_REQS)
    copy_source(target)
    with urllib.request.urlopen(RDS_CA_URL, timeout=30) as response:
        (target / "followthrough" / "rds-global-bundle.pem").write_bytes(response.read())
    prune(target)
    return target


def build_reader() -> Path:
    if not (MODEL / "trunk.onnx").exists():
        raise SystemExit("build/model is missing: run tools/export_model.py first")
    target = BUILD / "reader"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    pip_install(target, READER_REQS)
    copy_source(target)
    shutil.copytree(MODEL, target / "model")
    prune(target)
    return target


def main() -> None:
    for build in (build_api, build_reader):
        path = build()
        mb = size_mb(path)
        print(f"{path.relative_to(ROOT)}: {mb:.0f} MB unzipped")
        if mb > 245:
            raise SystemExit("package exceeds the 250 MB Lambda limit")


if __name__ == "__main__":
    main()
