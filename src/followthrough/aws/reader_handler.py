"""Reader Lambda: runs on each image uploaded to S3 under ``uploads/``.

It reads the image, writes the heatmap back to S3, and hands the result to
the API Lambda, which owns the database. This function has no database
access and no VPC; the API function has no internet access.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any
from urllib.parse import unquote_plus

import boto3

from followthrough.pipeline import read_and_store
from followthrough.reader import Reader
from followthrough.storage import S3Storage

log = logging.getLogger()
log.setLevel(logging.INFO)

REGION = os.environ.get("AWS_REGION", "ap-south-1")
_reader = Reader(
    os.environ.get("FOLLOWTHROUGH_MODEL_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "model"))
)
_storage = S3Storage(os.environ["FOLLOWTHROUGH_BUCKET"], REGION)
_lambda = boto3.client("lambda", region_name=REGION)
_API_FUNCTION = os.environ["FOLLOWTHROUGH_API_FUNCTION"]
_NOTIFIER_FUNCTION = os.environ.get("FOLLOWTHROUGH_NOTIFIER_FUNCTION")


def _send(payload: dict[str, Any]) -> dict[str, Any]:
    response = _lambda.invoke(FunctionName=_API_FUNCTION, Payload=json.dumps(payload).encode())
    body: dict[str, Any] = json.loads(response["Payload"].read() or b"null")
    if response.get("FunctionError"):
        raise RuntimeError(f"API function failed: {body}")
    return body


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    results = []
    for record in event.get("Records", []):
        key = unquote_plus(record["s3"]["object"]["key"])
        try:
            study_id, summary, heatmap_key = read_and_store(_reader, _storage, key)
            payload = {
                "followthrough_internal": "ai_result",
                "study_id": study_id,
                "image_key": key,
                "summary": summary,
                "heatmap_key": heatmap_key,
            }
        except Exception as exc:  # report the failure on the study rather than retrying forever
            log.exception("reader failed for %s", key)
            payload = {"followthrough_internal": "study_failed", "image_key": key, "error": f"Reader failed: {exc}"}
        results.append(_send(payload))
    _nudge_notifier()
    return {"results": results}


def _nudge_notifier() -> None:
    """Tell the ticket sync there is news, without waiting for it or depending on it."""
    if not _NOTIFIER_FUNCTION:
        return
    try:
        _lambda.invoke(FunctionName=_NOTIFIER_FUNCTION, InvocationType="Event", Payload=b"{}")
    except Exception:  # a ticketing problem must never fail an X-ray read
        log.exception("could not start the ticket sync")
