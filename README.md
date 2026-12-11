<div align="center">

# Followthrough

**From an AI flag on a chest X-ray to a confirmed diagnosis and treatment, with nobody lost in between.**

[![Live demo](https://img.shields.io/badge/live%20demo-ap--south--1-2ea44f?logo=amazonaws&logoColor=white)](https://d23j1qtcejejv0.cloudfront.net/)
[![CI](https://github.com/Dupahar/followthrough/actions/workflows/ci.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/ci.yml)
[![Deploy](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml)
[![CodeQL](https://github.com/Dupahar/followthrough/actions/workflows/codeql.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB)
![AWS serverless](https://img.shields.io/badge/AWS-serverless-FF9900)

**[Live demo](https://d23j1qtcejejv0.cloudfront.net/)** ·
[Screenshots](#screenshots) ·
[How it works](#how-it-works) ·
[CI/CD](#cicd) ·
[Roadmap](#roadmap) ·
[Docs](#documentation)

<img src="docs/images/doctor-read.png" alt="A doctor's view of a flagged chest X-ray: the image, the AI score against the site's threshold, and a heatmap of the areas that drove the score" width="820">

</div>

> **Prototype.** Decision support only, not for clinical use. Use synthetic or
> public data only.

## Live deployment

| | |
|---|---|
| **Web app** | https://d23j1qtcejejv0.cloudfront.net/ |
| **API health** | https://d23j1qtcejejv0.cloudfront.net/api/health |
| **Region** | AWS Mumbai (`ap-south-1`) |
| **Releases** | Every push to `main` that passes CI is deployed automatically ([Deploy workflow](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml)) |

Sign-in is through Amazon Cognito. Demo accounts (doctor, health worker,
programme officer, all with synthetic data) are shared on request: open an
issue or contact the maintainers. Or run it locally in two minutes with no
account at all (see [Quick start](#quick-start-local)).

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

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/images/dashboard.png" alt="Follow-through dashboard: how many flagged people reached each step"><br><sub><b>Programme officer:</b> how many flagged people reached each step, where cases are now and how closed cases ended.</sub></td>
    <td width="50%"><img src="docs/images/calibration.png" alt="Threshold calibration with an ROC curve and sensitivity and specificity with 95% confidence intervals"><br><sub><b>Site calibration:</b> ROC curve, sensitivity and specificity with 95% CIs per group, checked against the WHO targets.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/doctor-read.png" alt="Doctor's read with the X-ray, AI score and heatmap"><br><sub><b>Doctor:</b> the AI result stays hidden until opened; agreeing refers the person, disagreeing needs a reason.</sub></td>
    <td width="50%"><img src="docs/images/health-worker-case.png" alt="Health worker's case page with a progress tracker, next steps, stigma-safe message templates and history"><br><sub><b>Health worker:</b> a tracker shows how far the person has got; one tap records the next step; messages never name the disease.</sub></td>
  </tr>
  <tr>
    <td width="50%" align="center"><img src="docs/images/phone-tasks.png" alt="The health worker's task list on a phone, as stacked cards with deadlines" width="260"></td>
    <td width="50%"><b>Built for phones.</b><br><sub>Health workers in the field use phones, so every page works at phone width: lists become cards, deadlines show "Due in 24 h" or "Overdue by 2 d", and buttons are large enough to tap. The app is keyboard- and screen-reader-friendly, with no build step and no third-party scripts.</sub></td>
  </tr>
</table>

Screenshots come from the real app with synthetic demo data and a public
NIH ChestX-ray14 image ([`tools/readme_screenshots.py`](tools/readme_screenshots.py)).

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

### Architecture

Everything is serverless on AWS in Mumbai (`ap-south-1`), so it costs a few
dollars a month when idle and scales with screening camps.

```mermaid
flowchart LR
    user([Staff browser<br/>or phone]) --> cf[CloudFront]
    cf -- "/*" --> site[(S3<br/>web app)]
    cf -- "/api/*" --> api[API Gateway<br/>+ API Lambda]
    user -. sign in .-> cognito[Cognito]
    api --> db[(Aurora Serverless v2<br/>PostgreSQL, private)]
    user -- signed upload --> images[(S3<br/>X-ray images)]
    images -- new image --> reader[Reader Lambda<br/>ONNX model]
    reader -- score + heatmap --> api
    sched[EventBridge<br/>every 3 h] -- deadline check --> api
```

The database sits in private subnets with no internet route and IAM sign-in,
and pauses when idle. Failed reads go to a dead-letter queue; CloudWatch
alarms, a dashboard and X-Ray tracing come with the stack. Full diagram and
request paths: [docs/architecture.md](docs/architecture.md).

### Tech stack

| Layer | Built with |
|---|---|
| Web app | Plain JavaScript and CSS, no build step and no third-party code |
| API | Python 3.13, FastAPI, SQLAlchemy, Alembic, on AWS Lambda behind API Gateway |
| Database | Aurora Serverless v2 PostgreSQL 16 (SQLite for local development) |
| AI reader | TorchXRayVision DenseNet exported to ONNX, run with ONNX Runtime on Lambda (CPU), with a class activation heatmap |
| Sign-in | Amazon Cognito: hosted login with PKCE, optional authenticator-app MFA |
| Infrastructure | AWS CDK (Python): CloudFront, S3, EventBridge, SQS, SNS, CloudWatch, X-Ray |
| Quality | Ruff, strict mypy, pytest (SQLite and PostgreSQL), Playwright, CodeQL, pip-audit, Dependabot |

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

## CI/CD

Every change goes through the same pipeline, and production only ever runs a
commit that passed it:

```mermaid
flowchart LR
    push[Push or pull request] --> ci
    subgraph ci[CI]
        direction TB
        lint[Ruff lint + format<br/>strict mypy]
        tests[Tests on SQLite<br/>with 85% coverage gate<br/>and on PostgreSQL 16]
        e2e[Browser tests<br/>headless Chromium]
        audit[pip-audit<br/>CodeQL]
    end
    ci -- "passed, on main" --> deploy
    subgraph deploy[Deploy]
        direction TB
        oidc[Short-lived AWS credentials<br/>GitHub OIDC, no stored keys]
        cdk[Build Lambdas, CDK deploy,<br/>database migrations]
        check[Health check<br/>of the live site]
        oidc --> cdk --> check
    end
    deploy --> live([Live site])
```

- **Pull requests** run CI only; they never reach production credentials.
- **Pushes to `main`** that pass CI deploy that exact commit to AWS. Deploys run
  one at a time, and if several pushes land during one, only the newest goes
  out next.
- The deploy role can only use the CDK deployment roles, read the stack, run
  migrations and call the API function; the AWS account ID is masked in the
  public logs.
- Any commit can also be deployed by hand from the
  [Deploy workflow](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml).

To deploy from your own machine instead:

```powershell
.\.venv\Scripts\python.exe tools\deploy.py --demo
.\.venv\Scripts\python.exe tools\smoke_test.py
```

One command builds the Lambda packages (no Docker), deploys the CDK stack,
prepares the database and loads demo data; the smoke test then signs in as
three demo users, uploads an X-ray and moves the case through every step on
the live system. Set-up, costs and removal: [docs/deployment.md](docs/deployment.md).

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
| [Jira Service Management app](integrations/jira-forge/README.md) | Each case as a service-desk request with a deadline, and a Rovo agent for overdue cases |
| [Training a TB reader](training/README.md) | Data request for hospitals, checks, fine-tuning on a local GPU, evaluation, export |
| [Decisions](docs/adr/README.md) | Architecture decision records |
| [Changelog](CHANGELOG.md) | What changed in each version |

## Repository layout

```
src/followthrough/   workflow, triage, messages, reader, services, API, Lambda handlers
src/followthrough/migrations/   Alembic schema migrations
frontend/            web app (plain JavaScript and CSS, no build step, phone-friendly)
infra/               AWS CDK stacks: the app, and the GitHub deploy role
tools/               model export, Lambda build, deploy, add user, smoke test, replay failed reads, screenshots
tests/               unit, API, migration and runtime tests (SQLite and PostgreSQL); tests/e2e: browser tests
requirements/        exact versions bundled into the Lambdas
docs/                architecture, workflow, reader, API, deployment, runbook, threat model, ADRs, screenshots
.github/workflows/   CI, deploy, CodeQL
```

## What works today (v0.4)

- [x] **Screening intake:** register a person, upload a PNG or JPEG X-ray straight to S3, automatic image-quality checks
- [x] **AI read** with ONNX Runtime on Lambda (CPU), score against a versioned per-site threshold, and a heatmap
- [x] **Threshold calibration** from a site's own validation data, with lower thresholds for people aged 60+ or previously treated for TB
- [x] **Doctor's read**, with the AI result hidden until opened and a reason required to disagree
- [x] **Case workflow:** an owner and deadline at every step, escalation to a supervisor and then the programme officer, reopening lost cases
- [x] **Stigma-safe message templates** in English and Hindi (queued, not yet sent)
- [x] **Audit trail and follow-through dashboard** with headline numbers and a funnel from flag to treatment
- [x] **Phone-friendly web app:** case progress tracker, deadline countdowns, keyboard and screen-reader support
- [x] **Production basics:** Cognito sign-in with optional TOTP MFA, alarms, dashboard, tracing, dead-letter queue, backups, schema migrations
- [x] **CI/CD:** lint, strict types, 85%+ coverage, tests on SQLite and PostgreSQL 16, browser tests, CodeQL and pip-audit; automatic deploys from `main`

## Roadmap

| When | What |
|---|---|
| **Dec 2026** | **Jira Service Management integration:** each flagged case becomes a ticket with SLA timers matching its deadlines, and an AI agent summarises overdue cases for the programme officer |
| **Dec 2026 to Jan 2027** | **Field validation:** realistic deadlines for each step agreed with a district TB officer; what health workers need on their phones (25 interviews) |
| **Jan 2027** | **Voice reminders:** a voice agent that calls a flagged person (with consent) to book their follow-up test, without naming the disease |
| **Jan 2027** | **Agent-readable API:** read-only operations other AI agents can call, such as explaining a threshold or summarising district follow-through |
| **Feb 2027** | **First pilot** with an NGO or private screening network |
| **Before real patients** | A TB-validated AI reader (partner readers plug in through the API), SMS after TRAI DLT registration, enforced MFA, a DPDP Act and CDSCO review, and the open items in the [threat model](docs/threat-model.md) |

## Limits

- The built-in AI reader is a general chest X-ray model, **not validated for
  TB**. It makes the pipeline work end to end; a real deployment uses a
  TB-validated reader with a locally calibrated threshold.
- Deadlines are placeholders until agreed with a TB programme.
- Messages are queued, not sent: SMS in India needs TRAI DLT registration.
- No real patient data until the items in the last roadmap row are done.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please report security issues
privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). The demo reader uses the TorchXRayVision library and weights
(Apache-2.0; Cohen et al., MIDL 2022). No datasets or model weights are
included in this repository.
