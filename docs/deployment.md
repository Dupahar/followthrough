# Deployment

## Prerequisites

- AWS credentials for the target account (for example `aws sso login`)
- Python 3.11+ and Node.js 18+ (the CDK CLI runs through `npx`)
- The exported model (needs `torch` and `torchxrayvision` once):

```powershell
.\.venv\Scripts\python.exe -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install torchxrayvision==1.5.7 onnx==1.23.2
.\.venv\Scripts\python.exe tools\export_model.py build\model
```

Install `torch` and `torchvision` together from the CPU index: on Linux,
PyPI's `torchvision` is a CUDA build that does not work with CPU-only torch.
These are the versions the deploy workflow uses; it caches the exported
model, so it only runs the export when they or `tools/export_model.py` change.

## Deploy

```powershell
python -m venv infra\.venv
infra\.venv\Scripts\python.exe -m pip install -r infra\requirements.txt
.\.venv\Scripts\python.exe tools\deploy.py --demo
```

[`tools/deploy.py`](../tools/deploy.py):

1. Builds both Lambda packages for Linux arm64 from pinned wheels (no Docker).
2. Bootstraps CDK in the account if needed and deploys the `Followthrough` stack.
3. Creates the database role `ft_app` (IAM sign-in only) and its schema
   through the RDS Data API.
4. Runs the database migrations (the `migrate` job).
5. With `--demo`: loads synthetic data and creates five demo sign-ins
   (`demo-officer`, `demo-supervisor`, `demo-doctor`, `demo-worker`,
   `demo-radiographer`). Passwords go to `build/demo-credentials.txt`, which
   is git-ignored.

Re-run only the steps after the stack: `tools\deploy.py --skip-build --skip-cdk`.

## Deploy from GitHub (continuous deployment)

[`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) deploys
every push to `main` automatically once CI (lint, types, tests on SQLite and
PostgreSQL) has passed, using the exact commit CI tested. Pull requests are
never deployed. It uses one-hour credentials and no stored AWS keys. Deploys
run one at a time; if several pushes land during a deploy, only the newest is
deployed next. The Actions tab can also deploy any ref by hand
(**Deploy** > **Run workflow**).

One-time set-up:

1. Create the deploy role, trusted only for this repository's `production`
   environment ([`infra/deploy_access.py`](../infra/deploy_access.py)). It can
   only assume the CDK bootstrap roles, read the stack, run the database-role
   SQL and invoke the API function:

   ```powershell
   cd infra
   npx aws-cdk@2.1150.0 deploy FollowthroughDeployAccess -c github_repo=OWNER/REPO `
     -c github_owner_id=OWNER_ID -c github_repo_id=REPO_ID
   ```

   GitHub's OIDC token names the repository by its numeric IDs
   (`repo:OWNER@OWNER_ID/REPO@REPO_ID:environment:production`), so pass them:
   they are `owner.id` and `id` at `https://api.github.com/repos/OWNER/REPO`.
   For this repository: `github_owner_id=175353826`, `github_repo_id=1491682705`.
   Without them the role only trusts the older name-only subject, and
   GitHub's sign-in fails with "Not authorized to perform
   sts:AssumeRoleWithWebIdentity". If the account already has the GitHub
   OIDC provider, add `-c github_oidc_provider_arn=<its ARN>`.
2. In the repository settings, create the environment `production`, restrict
   it to the `main` branch, and add the environment **secret**
   `AWS_DEPLOY_ROLE_ARN` with the `DeployRoleArn` output. It is a secret, and
   the workflow masks the account ID, so the AWS account number never appears
   in the (public) Actions logs. To approve each deploy by hand instead, add
   required reviewers to the environment.
3. Push to `main`, or run the **Deploy** workflow from the Actions tab.

Demo data and demo sign-ins are never created from CI.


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

## Alarm emails

Alarms publish to an SNS topic. To get them by email, add your address to
the `context` block of `infra/cdk.json` on the deploying machine (do not
commit it), then deploy and confirm the email AWS sends:

```json
"alarm_email": "ops@example.org"
```

## Costs (Mumbai, approximate)

| Item | Idle | Notes |
|---|---|---|
| Aurora Serverless v2 | storage plus about one capacity-unit-hour a day | about $0.14 per capacity-unit-hour; pauses after 5 idle minutes |
| Secrets Manager | $0.40/month | database admin secret |
| Lambda, API Gateway, CloudFront, S3, SQS, SNS, Cognito Lite | about $0 at pilot volume | free tiers cover light use |
| CloudWatch alarms, dashboard, logs, X-Ray | about $0 | 5 alarms and 1 dashboard are inside the free tier; logs kept 30 days |

The first request after a pause waits about 15 seconds while the database
resumes.

## Remove

The database has deletion protection, so turn it off first:

```powershell
cd infra
npx aws-cdk@2.1150.0 deploy Followthrough -c allow_destroy=true
npx aws-cdk@2.1150.0 destroy Followthrough
```

The images bucket is retained and the database leaves a final snapshot, on
purpose. Delete them by hand if they hold nothing you need.
