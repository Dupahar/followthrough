# Deployment

## Prerequisites

- AWS credentials for the target account (for example `aws sso login`)
- Python 3.11+ and Node.js 18+ (the CDK CLI runs through `npx`)
- The exported model (needs `torch` and `torchxrayvision` once):

```powershell
.\.venv\Scripts\python.exe -m pip install torch torchxrayvision onnx
.\.venv\Scripts\python.exe tools\export_model.py build\model
```

## Deploy

```powershell
python -m venv infra\.venv
infra\.venv\Scripts\python.exe -m pip install "aws-cdk-lib==2.278.0" "constructs>=10,<11"
.\.venv\Scripts\python.exe tools\deploy.py --demo
```

[`tools/deploy.py`](../tools/deploy.py):

1. Builds both Lambda packages for Linux arm64 from pinned wheels (no Docker).
2. Bootstraps CDK in the account if needed and deploys the `Followthrough` stack.
3. Creates the database role `ft_app` (IAM sign-in only) and its schema
   through the RDS Data API.
4. Creates the tables.
5. With `--demo`: loads synthetic data and creates five demo sign-ins
   (`demo-officer`, `demo-supervisor`, `demo-doctor`, `demo-worker`,
   `demo-radiographer`). Passwords go to `build/demo-credentials.txt`, which
   is git-ignored.

Re-run only the steps after the stack: `tools\deploy.py --skip-build --skip-cdk`.

## Check it

```powershell
.\.venv\Scripts\python.exe tools\smoke_test.py
```

Signs in through the hosted login page as three demo users, uploads an X-ray
to S3, waits for the reader, and moves the case through the doctor's read and
the health worker's steps.

## Add staff

```powershell
.\.venv\Scripts\python.exe tools\add_user.py --site "Demo Diagnostic Centre" --login dr-sharma --name "Dr Sharma" --role doctor
```

Creates the staff record and a Cognito user with a random password, printed
once. Share it privately.

## Costs (Mumbai, approximate)

| Item | Idle | Notes |
|---|---|---|
| Aurora Serverless v2 | storage plus about one capacity-unit-hour a day | about $0.14 per capacity-unit-hour; pauses after 5 idle minutes |
| Secrets Manager | $0.40/month | database admin secret |
| Lambda, API Gateway, CloudFront, S3, Cognito Lite | about $0 at pilot volume | free tiers cover light use |

The first request after a pause waits about 15 seconds while the database
resumes.

## Remove

```powershell
cd infra
npx aws-cdk destroy Followthrough
```

The images bucket is retained and the database leaves a final snapshot, on
purpose. Delete them by hand if they hold nothing you need.
