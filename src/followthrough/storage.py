"""Image storage: S3 on AWS, a local folder in development.

Browsers upload straight to storage with a short-lived signed form, so image
bytes never pass through the API. Keys are always chosen by the server.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Protocol

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_TYPES = frozenset({"image/png", "image/jpeg"})
_KEY_RE = re.compile(r"^(uploads|heatmaps)/[0-9]+/[0-9]+/[A-Za-z0-9_.-]+$")


class Storage(Protocol):
    def upload_form(self, key: str, content_type: str) -> dict[str, Any]: ...
    def view_url(self, key: str) -> str: ...
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...


def check_key(key: str) -> str:
    if not _KEY_RE.match(key) or ".." in key:
        raise ValueError(f"invalid storage key {key!r}")
    return key


class LocalStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        # The key pattern already rules out traversal; also require the resolved
        # path (after symlinks) to stay inside the storage folder.
        root = os.path.realpath(self.root)
        path = os.path.realpath(os.path.join(root, check_key(key)))
        if not path.startswith(root + os.sep):
            raise ValueError(f"invalid storage key {key!r}")
        return Path(path)

    def upload_form(self, key: str, content_type: str) -> dict[str, Any]:
        check_key(key)
        return {"url": "/api/local-upload", "fields": {"key": key, "Content-Type": content_type}}

    def view_url(self, key: str) -> str:
        return f"/api/local-files/{check_key(key)}"

    def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class S3Storage:
    def __init__(self, bucket: str, region: str) -> None:
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        # Regional virtual-hosted URLs; signing is local, so no network is needed
        # to create upload or view links (the API runs without internet access).
        self._s3 = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=f"https://s3.{region}.amazonaws.com",
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )

    def upload_form(self, key: str, content_type: str) -> dict[str, Any]:
        form: dict[str, Any] = self._s3.generate_presigned_post(
            Bucket=self.bucket,
            Key=check_key(key),
            Fields={"Content-Type": content_type},
            Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, MAX_UPLOAD_BYTES]],
            ExpiresIn=600,
        )
        return form

    def view_url(self, key: str) -> str:
        url: str = self._s3.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": check_key(key)}, ExpiresIn=600
        )
        return url

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._s3.put_object(Bucket=self.bucket, Key=check_key(key), Body=data, ContentType=content_type)

    def get(self, key: str) -> bytes:
        data: bytes = self._s3.get_object(Bucket=self.bucket, Key=check_key(key))["Body"].read()
        return data


def make_storage(spec: str, region: str) -> Storage:
    kind, _, target = spec.partition(":")
    if kind == "local":
        return LocalStorage(target or "./.local-files")
    if kind == "s3":
        return S3Storage(target, region)
    raise ValueError(f"unknown storage {spec!r}")
