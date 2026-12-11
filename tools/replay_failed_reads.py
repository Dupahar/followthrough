"""List or replay X-ray reads that failed after Lambda's retry.

S3 invokes the reader asynchronously. When an invocation still fails after
one retry (for example the database was unreachable), Lambda puts the
original event on the FailedReads dead-letter queue. This tool shows those
messages and, with --replay, runs the reader again on each one and deletes the
message only when the read succeeds.

Usage:
    python tools/replay_failed_reads.py            # list only
    python tools/replay_failed_reads.py --replay   # re-run and clear
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import boto3

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "build" / "cdk-outputs.json"


def _queue_url() -> str:
    outputs = json.loads(OUTPUTS.read_text(encoding="utf-8"))["Followthrough"]
    return str(outputs["FailedReadsQueueUrl"])


def _keys(payload: dict[str, Any]) -> list[str]:
    return [r.get("s3", {}).get("object", {}).get("key", "?") for r in payload.get("Records", [])]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", action="store_true", help="re-run the reader and delete messages that succeed")
    parser.add_argument("--region", default="ap-south-1")
    args = parser.parse_args()

    sqs = boto3.client("sqs", region_name=args.region)
    lam = boto3.client("lambda", region_name=args.region)
    url = _queue_url()
    seen = replayed = failed = 0
    while True:
        batch = sqs.receive_message(
            QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=1, VisibilityTimeout=120 if args.replay else 0
        ).get("Messages", [])
        if not batch:
            break
        for message in batch:
            seen += 1
            body = json.loads(message["Body"])
            context = body.get("requestContext", {})
            payload = body.get("requestPayload", {})
            error = body.get("responseContext", {}).get("functionError") or body.get("responsePayload")
            print(f"- {context.get('approximateInvokeCount', '?')} attempt(s), keys={_keys(payload)}, error={error}")
            if not args.replay:
                continue
            function = context["functionArn"].rsplit(":", 1)[0] if context.get("functionArn") else None
            if not function:
                print("  cannot replay: message has no function ARN")
                failed += 1
                continue
            result = lam.invoke(FunctionName=function, Payload=json.dumps(payload).encode())
            if result.get("FunctionError"):
                print(f"  replay failed: {result['Payload'].read().decode()[:300]}")
                failed += 1
                continue
            sqs.delete_message(QueueUrl=url, ReceiptHandle=message["ReceiptHandle"])
            replayed += 1
            print("  replayed and removed from the queue")
        if not args.replay:
            break  # listing only: one batch, left on the queue untouched
    print(f"{seen} message(s) seen, {replayed} replayed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
