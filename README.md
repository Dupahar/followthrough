<div align="center">

# Followthrough

**From an AI flag on a chest X-ray to a confirmed diagnosis and treatment, with nobody lost in between.**

[![CI](https://github.com/Dupahar/followthrough/actions/workflows/ci.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Dupahar/followthrough/actions/workflows/codeql.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![AWS serverless](https://img.shields.io/badge/AWS-serverless-FF9900)

</div>

> **Prototype.** Decision support only, not for clinical use. Use synthetic or
> public data only.

## The problem

AI can now read chest X-rays for signs of tuberculosis in seconds, and India's
TB programme already uses AI X-ray reading in its screening campaigns. But a flag on an
X-ray is only the first step. The person still needs a doctor's review, a
confirmatory test and the start of treatment, and that is where people are
lost: in one Bihar programme, **56% of people with presumptive TB never got
the next test**. Nobody owned the next step, deadlines slipped, and nobody
noticed.

## What Followthrough does

Followthrough is the workflow around any AI reader. Every flagged person gets
a **named owner and a deadline at every step**, until they start treatment or
their case is closed for a recorded reason.

| | |
|---|---|
| **Upload and read** | A radiographer uploads the X-ray; an AI reader scores it, checks image quality and shows where it looked. Any partner reader can plug in. |
| **Site-calibrated triage** | Each site calibrates a threshold per AI reader on its own validation data (sensitivity and specificity with 95% confidence intervals against the WHO targets) and saves it as a versioned rule, with lower thresholds for people aged 60+ or previously treated for TB, whom AI under-detects. |
| **The doctor decides** | The AI result stays hidden until the doctor opens it, and the read records whether they did. Disagreeing needs a reason. |
| **Owners, deadlines, escalation** | Missed deadlines go to a supervisor, then to the programme officer as "lost", and lost cases can be reopened where they stopped. |
| **Stigma-safe messages** | Reminders never name the disease, the test or a result, checked on every message. |
| **Audit trail and dashboard** | Every change is logged; the dashboard shows how many people reach each step. |

## How it works

```mermaid
flowchart LR
    A[Upload X-ray] --> B{AI reader<br/>+ site threshold}
    B -- below --> R[Routine]
    B -- poor image --> Q[Re-take<br/>radiographer]
    B -- flagged --> C[Doctor's read]
    C -- disagrees --> X[Closed]
    C -- agrees --> D[Referred<br/>health worker]
    D --> E[Sample collected]
    E --> F[Confirmed]
    F --> G[Treatment started]
    D & E & F -. deadline missed .-> L[Escalated, then lost<br/>programme officer]
    L -. reopen .-> D
```

Runs serverless on AWS in Mumbai: CloudFront and S3 for the web app, Cognito
for sign-in, API Gateway and Lambda for the API, Aurora Serverless v2
PostgreSQL (private, IAM-authenticated, pauses when idle), and an
S3-triggered Lambda running the AI model with ONNX Runtime. Alarms, a
dashboard, tracing and a dead-letter queue for failed reads come with it.
Idle cost is a few dollars a month. See [docs/architecture.md](docs/architecture.md).

## Quick start (local)

```powershell
git clone https://github.com/Dupahar/followthrough.git
cd followthrough
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements\lambda-api.txt -r requirements\lambda-reader.txt
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m followthrough.demo        # synthetic demo data
.\.venv\Scripts\python.exe -m uvicorn followthrough.api:app --reload
```

Open http://127.0.0.1:8000 and pick a demo staff member. To score real
uploads locally, export the model once (see [docs/ai-reader.md](docs/ai-reader.md)).
Run the checks CI runs:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest --cov
```

Browser tests drive the web app in headless Chromium:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[e2e]"
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -m e2e tests\e2e
```

On macOS/Linux use `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`.

## Deploy to AWS

```powershell
.\.venv\Scripts\python.exe tools\deploy.py --demo
.\.venv\Scripts\python.exe tools\smoke_test.py
```

One command builds the Lambda packages (no Docker), deploys the CDK stack,
prepares the database and loads demo data; the smoke test then exercises the
live system end to end. See [docs/deployment.md](docs/deployment.md).

## Documentation

| | |
|---|---|
| [Architecture](docs/architecture.md) | AWS components, request paths, design choices, scaling, data model |
| [Case workflow](docs/workflow.md) | States, owners, deadlines, escalation, triage rules, messages |
| [AI reader](docs/ai-reader.md) | The built-in model, preprocessing, quality checks, heatmaps, plugging in other readers |
| [API](docs/api.md) | Endpoints and permissions |
| [Deployment](docs/deployment.md) | Deploying, adding staff, alarm emails, costs, removal |
| [Runbook](docs/runbook.md) | Alarms, failed reads, rollbacks, routine operations |
| [Threat model](docs/threat-model.md) | Assets, trust boundaries, threats, controls and open gaps |
| [Decisions](docs/adr/README.md) | Architecture decision records |
| [Changelog](CHANGELOG.md) | What changed in each version |

## Repository layout

```
src/followthrough/   workflow, triage, messages, reader, services, API, Lambda handlers
frontend/            web app (plain JavaScript, no build step)
infra/               AWS CDK stack
src/followthrough/migrations/   Alembic schema migrations
tools/               model export, Lambda build, deploy, add user, smoke test, replay failed reads
tests/               unit, API, migration and runtime tests (SQLite and PostgreSQL)
requirements/        exact versions bundled into the Lambdas
docs/                architecture, workflow, reader, API, deployment, runbook, threat model, ADRs
```

## Status and limits

- The built-in AI reader is a general chest X-ray model, **not validated for
  TB**. It makes the pipeline work end to end; a real deployment uses a
  TB-validated reader with a locally calibrated threshold.
- Deadlines are placeholders until agreed with a TB programme.
- Messages are queued, not sent: SMS in India needs TRAI DLT registration.
- Before any real patient data: a legal and regulatory review (DPDP Act,
  CDSCO medical device software guidance), enforced multi-factor sign-in,
  and the open items in the [threat model](docs/threat-model.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please report security issues
privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The demo reader uses the TorchXRayVision library and weights
(Apache-2.0; Cohen et al., MIDL 2022). No datasets or model weights are
included in this repository.
