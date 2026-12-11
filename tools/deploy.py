"""Build and deploy Followthrough to AWS, then prepare the database.

    python tools/deploy.py            # build, deploy, migrate
    python tools/deploy.py --demo     # ... and load synthetic demo data + demo sign-ins
    python tools/deploy.py --skip-build --skip-cdk --demo   # only the post-deploy steps

Needs: AWS credentials for the target account, Node.js (for the CDK CLI via
npx), the infra/.venv with aws-cdk-lib, and build/model from
tools/export_model.py.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import string
import subprocess
import sys
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra"
OUTPUTS = ROOT / "build" / "cdk-outputs.json"
CREDENTIALS = ROOT / "build" / "demo-credentials.txt"
REGION = os.environ.get("AWS_REGION", "ap-south-1")
# The CDK app runs in infra/.venv; the path differs between Windows and Linux (CI).
CDK_APP = (r".venv\Scripts\python.exe" if os.name == "nt" else ".venv/bin/python") + " app.py"
CDK = ["npx", "--yes", "aws-cdk@2.1150.0"]
STACK = "Followthrough"
DB_NAME = "followthrough"
DB_APP_USER = "ft_app"

DEMO_LOGINS = {
    "officer": "demo-officer",
    "supervisor": "demo-supervisor",
    "doctor": "demo-doctor",
    "worker": "demo-worker",
    "radiographer": "demo-radiographer",
}

# Creates the app's own database role, which signs in with IAM tokens only
# (no password), and gives it its own schema.
DB_SETUP_SQL = [
    f"DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{DB_APP_USER}') "
    f"THEN CREATE ROLE {DB_APP_USER} LOGIN; END IF; END $$",
    f"GRANT rds_iam TO {DB_APP_USER}",
    f"GRANT CONNECT ON DATABASE {DB_NAME} TO {DB_APP_USER}",
    # PostgreSQL 16: the admin may not create objects owned by another role,
    # so it owns the schema and lets the app create (and own) its tables.
    "CREATE SCHEMA IF NOT EXISTS ft",
    f"GRANT USAGE, CREATE ON SCHEMA ft TO {DB_APP_USER}",
    f"ALTER ROLE {DB_APP_USER} SET search_path = ft",
]


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None) -> None:
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, env=env, check=True, shell=(os.name == "nt"))


def cdk_env() -> dict:
    account = boto3.client("sts", region_name=REGION).get_caller_identity()["Account"]
    return {**os.environ, "CDK_DEFAULT_ACCOUNT": account, "CDK_DEFAULT_REGION": REGION}


def deploy_cdk() -> None:
    env = cdk_env()
    cfn = boto3.client("cloudformation", region_name=REGION)
    try:
        cfn.describe_stacks(StackName="CDKToolkit")
    except ClientError:
        run([*CDK, "bootstrap", "--app", CDK_APP, f"aws://{env['CDK_DEFAULT_ACCOUNT']}/{REGION}"], cwd=INFRA, env=env)
    run(
        [*CDK, "deploy", STACK, "--app", CDK_APP, "--require-approval", "never", "--outputs-file", str(OUTPUTS)],
        cwd=INFRA,
        env=env,
    )


def outputs() -> dict[str, str]:
    return json.loads(OUTPUTS.read_text())[STACK]


def setup_database(out: dict[str, str]) -> None:
    data = boto3.client("rds-data", region_name=REGION)
    for sql in DB_SETUP_SQL:
        for _attempt in range(20):
            try:
                data.execute_statement(
                    resourceArn=out["ClusterArn"], secretArn=out["DbSecretArn"], database=DB_NAME, sql=sql
                )
                break
            except ClientError as exc:
                code = exc.response["Error"]["Code"]
                message = str(exc)
                if (
                    code == "DatabaseResumingException"
                    or "resuming" in message.lower()
                    or code == "ServiceUnavailableError"
                ):
                    print("  database is resuming; waiting...")
                    time.sleep(10)
                    continue
                raise
        else:
            raise SystemExit("database did not resume in time")
    print("database role ready")


def invoke(out: dict[str, str], payload: dict) -> dict:
    client = boto3.client("lambda", region_name=REGION)
    for attempt in range(6):
        response = client.invoke(FunctionName=out["ApiFunctionName"], Payload=json.dumps(payload).encode())
        body = json.loads(response["Payload"].read() or b"null")
        if not response.get("FunctionError"):
            return body
        print(f"  attempt {attempt + 1} failed: {body.get('errorMessage') if isinstance(body, dict) else body}")
        time.sleep(15)  # usually the database waking up
    raise SystemExit(f"internal job {payload['followthrough_internal']} failed")


def new_password() -> str:
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(20))
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def ensure_user(pool_id: str, username: str, *, permanent: bool = False) -> str | None:
    """Create a Cognito user with a random password. Returns it, or None if the user existed.

    Real staff get a temporary password that must be changed at first sign-in,
    so nobody else ever knows their password. Only the demo accounts, which the
    smoke test signs in with, get permanent ones.
    """
    idp = boto3.client("cognito-idp", region_name=REGION)
    try:
        idp.admin_create_user(UserPoolId=pool_id, Username=username, MessageAction="SUPPRESS")
    except idp.exceptions.UsernameExistsException:
        return None
    password = new_password()
    idp.admin_set_user_password(UserPoolId=pool_id, Username=username, Password=password, Permanent=permanent)
    return password


def load_demo(out: dict[str, str]) -> None:
    result = invoke(out, {"followthrough_internal": "seed_demo", "logins": DEMO_LOGINS})
    print("demo data:", result)
    lines = []
    for login in DEMO_LOGINS.values():
        password = ensure_user(out["UserPoolId"], login, permanent=True)
        if password:
            lines.append(f"{login}\t{password}")
    if lines:
        CREDENTIALS.parent.mkdir(parents=True, exist_ok=True)
        with CREDENTIALS.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"new demo sign-ins written to {CREDENTIALS.relative_to(ROOT)} (keep private; not in git)")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="load synthetic demo data and demo sign-ins")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--skip-cdk", action="store_true")
    args = parser.parse_args()

    if not args.skip_build:
        run([sys.executable, str(ROOT / "tools" / "build_lambda.py")])
    if not args.skip_cdk:
        deploy_cdk()
    out = outputs()
    setup_database(out)
    print("migrate:", invoke(out, {"followthrough_internal": "migrate"}))
    if args.demo:
        load_demo(out)
    print(f"\nSite: {out['SiteUrl']}")


if __name__ == "__main__":
    main()
