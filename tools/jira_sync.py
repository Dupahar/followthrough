"""Connect the deployed system to the Jira Service Management app, or sync now.

    python tools/jira_sync.py connect --url WEBTRIGGER_URL --service-desk 4 --request-type 17
    python tools/jira_sync.py now
    python tools/jira_sync.py disconnect

``connect`` makes a random shared secret, stores it and the web trigger URL
in Parameter Store (the secret encrypted), tells the Forge app which service
desk and request type to use, and prints the one ``forge variables`` command
to run so the app knows the secret too. ``now`` runs a sync immediately
instead of waiting for the next X-ray or the three-hourly run.

See integrations/jira-forge/README.md for the whole set-up.
"""

from __future__ import annotations

import argparse
import json
import secrets
import urllib.request

import boto3
from deploy import REGION, outputs

PREFIX = "/followthrough/jira"


def post(url: str, secret: str, body: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Followthrough-Secret": secret},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"{}")


def connect(args: argparse.Namespace) -> None:
    if not args.url.startswith("https://"):
        raise SystemExit("the web trigger URL must start with https://")
    ssm = boto3.client("ssm", region_name=REGION)
    secret = secrets.token_urlsafe(32)
    ssm.put_parameter(Name=f"{PREFIX}/webtrigger-url", Value=args.url, Type="String", Overwrite=True)
    ssm.put_parameter(Name=f"{PREFIX}/secret", Value=secret, Type="SecureString", Overwrite=True)
    print("Saved the web trigger URL and a new secret in Parameter Store.")
    print("\n1. Give the Forge app the same secret (run in integrations/jira-forge):\n")
    print(f"   forge variables set --encrypt FOLLOWTHROUGH_SECRET {secret}")
    print("   forge deploy\n")
    print("2. Then tell the app which service desk to use:\n")
    print(
        f"   python tools/jira_sync.py configure --service-desk {args.service_desk} --request-type {args.request_type}"
    )


def _settings() -> tuple[str, str]:
    ssm = boto3.client("ssm", region_name=REGION)
    names = [f"{PREFIX}/webtrigger-url", f"{PREFIX}/secret"]
    found = {p["Name"]: p["Value"] for p in ssm.get_parameters(Names=names, WithDecryption=True)["Parameters"]}
    if len(found) < 2:
        raise SystemExit("not connected yet: run 'connect' first")
    return found[names[0]], found[names[1]]


def configure(args: argparse.Namespace) -> None:
    url, secret = _settings()
    body = {"op": "configure", "serviceDeskId": str(args.service_desk), "requestTypeId": str(args.request_type)}
    print(post(url, secret, body))


def now(_args: argparse.Namespace) -> None:
    client = boto3.client("lambda", region_name=REGION)
    response = client.invoke(FunctionName=outputs()["NotifierFunctionName"], Payload=b"{}")
    print(json.loads(response["Payload"].read() or b"null"))


def disconnect(_args: argparse.Namespace) -> None:
    ssm = boto3.client("ssm", region_name=REGION)
    ssm.delete_parameters(Names=[f"{PREFIX}/webtrigger-url", f"{PREFIX}/secret"])
    print("Removed the settings: the sync now does nothing. Existing Jira requests are left as they are.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("connect")
    c.add_argument("--url", required=True, help="from: forge webtrigger create")
    c.add_argument("--service-desk", type=int, required=True)
    c.add_argument("--request-type", type=int, required=True)
    c.set_defaults(run=connect)
    g = commands.add_parser("configure")
    g.add_argument("--service-desk", type=int, required=True)
    g.add_argument("--request-type", type=int, required=True)
    g.set_defaults(run=configure)
    commands.add_parser("now").set_defaults(run=now)
    commands.add_parser("disconnect").set_defaults(run=disconnect)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
