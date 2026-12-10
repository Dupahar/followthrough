"""Read an uploaded image and store its heatmap. Shared by the AWS reader
Lambda and the local development server."""

from __future__ import annotations

import re
from typing import Any

from followthrough.storage import Storage, check_key

_UPLOAD_RE = re.compile(r"^uploads/(?P<site>[0-9]+)/(?P<study>[0-9]+)/(?P<token>[A-Za-z0-9_-]+)\.(png|jpg|jpeg)$")


def parse_upload_key(key: str) -> tuple[int, int, str]:
    match = _UPLOAD_RE.match(check_key(key))
    if not match:
        raise ValueError(f"not an upload key: {key!r}")
    return int(match["site"]), int(match["study"]), match["token"]


def read_and_store(reader: Any, storage: Storage, image_key: str) -> tuple[int, dict[str, Any], str | None]:
    """Return (study_id, reader summary, heatmap key or None)."""
    site_id, study_id, token = parse_upload_key(image_key)
    result = reader.read(storage.get(image_key))
    heatmap_key = None
    if result.heatmap_png:
        heatmap_key = f"heatmaps/{site_id}/{study_id}/{token}.png"
        storage.put(heatmap_key, result.heatmap_png, "image/png")
    return study_id, result.summary(), heatmap_key
