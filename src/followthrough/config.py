"""Settings, read once from environment variables.

Local development (the defaults): SQLite file, "dev" sign-in (pick a staff
member; the browser sends X-Staff-Id), images stored in a local folder.

On AWS (set by the CDK stack): Aurora PostgreSQL with IAM database auth,
Cognito access tokens verified by API Gateway, images in S3.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    auth_mode: str  # "dev" or "jwt"
    database_url: str | None
    db_host: str | None
    db_name: str
    db_user: str
    region: str
    storage: str  # "local:<dir>" or "s3:<bucket>"
    model_dir: str | None
    frontend_dir: str | None

    @property
    def uses_iam_db(self) -> bool:
        return self.db_host is not None


def _default_frontend() -> str | None:
    # src/followthrough/config.py -> project root /frontend
    candidate = Path(__file__).resolve().parents[2] / "frontend"
    return str(candidate) if candidate.is_dir() else None


def load_settings() -> Settings:
    env = os.environ.get
    auth = env("FOLLOWTHROUGH_AUTH", "dev")
    if auth not in ("dev", "jwt"):
        raise ValueError("FOLLOWTHROUGH_AUTH must be 'dev' or 'jwt'")
    db_host = env("FOLLOWTHROUGH_DB_HOST")
    return Settings(
        auth_mode=auth,
        database_url=None if db_host else env("FOLLOWTHROUGH_DB", "sqlite:///./followthrough.db"),
        db_host=db_host,
        db_name=env("FOLLOWTHROUGH_DB_NAME", "followthrough"),
        db_user=env("FOLLOWTHROUGH_DB_USER", "ft_app"),
        region=env("AWS_REGION", env("AWS_DEFAULT_REGION", "ap-south-1")),
        storage=env("FOLLOWTHROUGH_STORAGE", "local:./.local-files"),
        model_dir=env("FOLLOWTHROUGH_MODEL_DIR")
        or (str(Path("build/model")) if Path("build/model/trunk.onnx").exists() else None),
        frontend_dir=env("FOLLOWTHROUGH_FRONTEND_DIR") or _default_frontend(),
    )


@lru_cache(maxsize=1)
def settings() -> Settings:
    return load_settings()
