"""Notifier Lambda: sends case changes to an outside ticketing system.

The API Lambda has no internet access, so it cannot call anything outside
AWS. This small function runs outside the VPC: it asks the API Lambda which
cases changed (no personal data; see services.case_feed) and posts them to a
web trigger, currently the Followthrough Forge app for Jira Service
Management (integrations/jira-forge).

It runs after each X-ray read and on a schedule, when the database is awake
anyway. Until the two settings below exist in Parameter Store it does
nothing, so it is safe to deploy before the integration is set up:

    <prefix>/webtrigger-url   the Forge web trigger URL (https only)
    <prefix>/secret           shared secret, SecureString

The receiver keeps the cursor (the last event it has processed), so a
failed run is simply repeated from the same place next time.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Any

import boto3

log = logging.getLogger()
log.setLevel(logging.INFO)

REGION = os.environ.get("AWS_REGION", "ap-south-1")
PREFIX = os.environ.get("FOLLOWTHROUGH_NOTIFY_PARAMS", "/followthrough/jira")
MAX_BATCHES = 10
BATCH = 100


def _settings(ssm: Any) -> tuple[str, str] | None:
    names = [f"{PREFIX}/webtrigger-url", f"{PREFIX}/secret"]
    found = {p["Name"]: p["Value"] for p in ssm.get_parameters(Names=names, WithDecryption=True)["Parameters"]}
    if len(found) < 2:
        return None
    url, secret = found[names[0]].strip(), found[names[1]].strip()
    if not url.startswith("https://") or not secret:
        raise ValueError("the web trigger URL must start with https:// and the secret must not be empty")
    return url, secret


def _post(url: str, secret: str, body: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(  # noqa: S310 - the URL is checked to be https in _settings
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Followthrough-Secret": secret},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=25) as response:  # noqa: S310
        parsed: dict[str, Any] = json.loads(response.read() or b"{}")
        return parsed


def _feed(lambda_client: Any, after: int) -> dict[str, Any]:
    response = lambda_client.invoke(
        FunctionName=os.environ["FOLLOWTHROUGH_API_FUNCTION"],
        Payload=json.dumps({"followthrough_internal": "case_feed", "after_event_id": after, "limit": BATCH}).encode(),
    )
    body: dict[str, Any] = json.loads(response["Payload"].read() or b"{}")
    if response.get("FunctionError"):
        raise RuntimeError(f"API function failed: {body}")
    return body


def sync(ssm: Any, lambda_client: Any, post: Any = _post) -> dict[str, Any]:
    settings = _settings(ssm)
    if settings is None:
        return {"skipped": "ticket sync is not configured"}
    url, secret = settings
    site_url = os.environ.get("FOLLOWTHROUGH_SITE_URL", "")
    cursor = int(post(url, secret, {"op": "cursor"}).get("cursor", 0))
    sent = 0
    for _ in range(MAX_BATCHES):
        feed = _feed(lambda_client, cursor)
        if not feed["cases"]:
            break
        result = post(
            url, secret, {"op": "upsert", "cases": feed["cases"], "cursor": feed["cursor"], "site_url": site_url}
        )
        if not result.get("ok"):
            raise RuntimeError(f"the receiver refused the batch: {result}")
        sent += len(feed["cases"])
        cursor = int(feed["cursor"])
        if not feed["more"]:
            break
    return {"cases_sent": sent, "cursor": cursor}


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    result = sync(boto3.client("ssm", region_name=REGION), boto3.client("lambda", region_name=REGION))
    log.info("ticket sync: %s", result)
    return result
