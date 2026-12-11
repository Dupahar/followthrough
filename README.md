<div align="center">

<img src="docs/assets/banner.svg" alt="Followthrough" width="100%"/>

<br/>

**An AI flags a chest X-ray in seconds. Followthrough makes sure the person reaches the test and the treatment.**

<br/>

[![Live demo](https://img.shields.io/badge/Live_demo-AWS_Mumbai-1b64be?style=for-the-badge&logo=amazonwebservices&logoColor=white)](https://d23j1qtcejejv0.cloudfront.net/)
[![License: MIT](https://img.shields.io/badge/License-MIT-1b64be?style=for-the-badge)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.13-141a26?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-141a26?style=for-the-badge&logo=fastapi&logoColor=2dd4bf)
![AWS Lambda](https://img.shields.io/badge/AWS_Serverless-141a26?style=for-the-badge&logo=awslambda&logoColor=ff9900)
![PyTorch](https://img.shields.io/badge/PyTorch-141a26?style=for-the-badge&logo=pytorch&logoColor=ee4c2c)

[![CI](https://github.com/Dupahar/followthrough/actions/workflows/ci.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/ci.yml)
[![Deploy](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml)
[![CodeQL](https://github.com/Dupahar/followthrough/actions/workflows/codeql.yml/badge.svg)](https://github.com/Dupahar/followthrough/actions/workflows/codeql.yml)

[Video](#-launch-video) ·
[What it does](#-what-it-does) ·
[Features](#-features) ·
[Screenshots](#%EF%B8%8F-screenshots) ·
[How it works](#-how-it-works) ·
[Quick start](#-quick-start) ·
[The model](#-the-model) ·
[Integrations](#-integrations) ·
[Roadmap](#%EF%B8%8F-roadmap)

</div>

---

## 🎬 Launch video

<div align="center">

<a href="https://dupahar.github.io/followthrough/docs/launch-video/Followthrough_Launch_Video.mp4">
  <img src="docs/assets/launch-teaser.gif" alt="Followthrough launch video teaser" width="88%"/>
</a>

**[▶ Watch the full launch video](https://dupahar.github.io/followthrough/docs/launch-video/Followthrough_Launch_Video.mp4)** · 2 min 8 s · 1080p · [download](docs/launch-video/Followthrough_Launch_Video.mp4)
&nbsp;|&nbsp;
**[▶ 3-minute walkthrough](https://dupahar.github.io/followthrough/docs/launch-video/Followthrough_Walkthrough_3min.mp4)** · [download](docs/launch-video/Followthrough_Walkthrough_3min.mp4)

</div>

<details>
<summary><b>🎞️ All 15 scenes at a glance</b></summary>
<br/>
<img src="docs/assets/storyboard.png" alt="Storyboard of the 15 scenes in the launch video" width="100%"/>
<br/>
<sub>The video is generated from code: <code>docs/launch-video/scenes/*.html</code> are built, rendered and scored by <code>video/launch/</code>. Every product shot is a real screenshot.</sub>
</details>

**[▶ Agent page demo](https://dupahar.github.io/followthrough/docs/launch-video/Followthrough_Agent_Page_Demo.mp4)** (97 s): the [public page for AI agents](https://d23j1qtcejejv0.cloudfront.net/agents.html) running in a browser

<sub>All videos are built in code from the real app ([`video/`](video/)). The launch video has original synthesised music; the walkthrough and the agent demo use a synthetic voice.</sub>

## 🩺 What it does

AI can now read chest X-rays for signs of tuberculosis in seconds, and India's TB programme already uses AI X-ray
reading in its screening campaigns. But a flag is only the first step. The person still needs a doctor's review, a
confirmatory test and the start of treatment, and that is where people are lost: in one Bihar programme,
**56% of people with presumptive TB never got the next test**. Nobody owned the next step, deadlines slipped, and
nobody noticed.

Followthrough is the workflow around any AI reader. Every flagged person gets a **named owner and a deadline at every
step**, until they start treatment or their case is closed for a recorded reason.

<div align="center">
  <img src="docs/images/doctor-read.png" alt="A doctor's view of a flagged chest X-ray: the image, the AI score against the site's threshold, and a heatmap of the areas that drove the score" width="92%"/>
  <br/><sub><i>The doctor's read: the X-ray, the AI score against the site's threshold, and where the AI looked.</i></sub>
</div>

> [!IMPORTANT]
> **Prototype.** Decision support only, not for clinical use, and not a medical device. Use synthetic or public data only.

### 🌐 Live deployment

| | |
|---|---|
| **Web app** | https://d23j1qtcejejv0.cloudfront.net/ |
| **API health** | https://d23j1qtcejejv0.cloudfront.net/api/health |
| **Region** | AWS Mumbai (`ap-south-1`) |
| **Releases** | Every push to `main` that passes CI is deployed automatically ([Deploy workflow](https://github.com/Dupahar/followthrough/actions/workflows/deploy.yml)) |

Sign-in is through Amazon Cognito. Demo accounts (doctor, health worker, programme officer, all with synthetic data)
are shared on request: open an issue. Or run it locally in two minutes with no account (see
[Quick start](#-quick-start)).

## ✨ Features

<table>
<tr>
<td width="33%" valign="top">

### 🩻 Upload and read
A radiographer uploads the film; an AI reader scores it in under a minute, checks image quality and shows where it
looked. **Any partner reader can plug in** through the API.

</td>
<td width="33%" valign="top">

### 🎯 Site-calibrated triage
Each site calibrates its own threshold per reader, with 95% confidence intervals against the **WHO targets**, and
lower thresholds for people aged 60+ or previously treated, whom AI under-detects.

</td>
<td width="33%" valign="top">

### 👩‍⚕️ The doctor decides
The AI result **stays hidden until the doctor opens it**, and the read records whether they did. Disagreeing needs a
reason.

</td>
</tr>
<tr>
<td valign="top">

### ⏱️ Owners and deadlines
Every step has a name and a date. Missed deadlines go to a supervisor, then to the programme officer as **lost**, and
lost cases reopen exactly where they stopped.

</td>
<td valign="top">

### 🤫 Stigma-safe messages
Reminders in English and Hindi that **never name the disease, the test or a result**, checked on every message.
Anyone can read a phone screen.

</td>
<td valign="top">

### 📊 Audit trail and dashboard
Every read, hand-off and escalation is recorded. The dashboard shows how many people reach each step and who is past
deadline now.

</td>
</tr>
<tr>
<td valign="top">

### 📱 Built for phones
Health workers use it in the field: lists become cards, deadlines read "Due in 24 h" or "Overdue by 2 d". Keyboard-
and screen-reader-friendly.

</td>
<td valign="top">

### 🎫 Jira Service Management
Each case becomes a service-desk request with its deadline, and a **Rovo agent** summarises overdue cases, with no
personal data in Jira.

</td>
<td valign="top">

### ☁️ Runs itself
Serverless on AWS for a few dollars a month when idle; every change that passes 160+ tests is **deployed
automatically**.

</td>
</tr>
</table>

## 🖼️ Screenshots

<table>
<tr>
<td width="50%"><img src="docs/images/dashboard.png" alt="Follow-through dashboard"/><br/><sub><b>Dashboard</b>: how many flagged people reached each step</sub></td>
<td width="50%"><img src="docs/images/calibration.png" alt="Threshold calibration with an ROC curve"/><br/><sub><b>Calibration</b>: ROC curve, sensitivity and specificity with 95% CIs, WHO targets</sub></td>
</tr>
<tr>
<td><img src="docs/images/doctor-read.png" alt="Doctor's read with the X-ray, AI score and heatmap"/><br/><sub><b>Doctor's read</b>: AI hidden until opened; disagreeing needs a reason</sub></td>
<td><img src="docs/images/health-worker-case.png" alt="Health worker's case page with a progress tracker"/><br/><sub><b>Health worker</b>: progress tracker, one-tap next step, safe messages</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/images/phone-tasks.png" alt="The health worker's task list on a phone" width="260"/></td>
<td><b>On a phone</b><br/><sub>The health worker's task list as cards, soonest deadline first.</sub></td>
</tr>
</table>

<sub>All people in the screenshots are synthetic. The X-ray is a public NIH ChestX-ray14 image. Regenerate with <a href="tools/readme_screenshots.py"><code>tools/readme_screenshots.py</code></a>.</sub>

## 🔄 How it works

<div align="center">
  <img src="docs/assets/pipeline.svg" alt="Followthrough pipeline: upload, AI read against the site's threshold, doctor's read, referral, sample collected, confirmed, treatment started; missed deadlines escalate and lost cases can be reopened" width="100%"/>
</div>

### Who does what

| Role | What they do |
|---|---|
| 🧑‍🔬 **Radiographer** | Finds or registers the person and uploads the X-ray. If the image fails the quality check, the re-take comes back to them. |
| 👩‍⚕️ **Doctor** | Reads each flagged film, with the AI result hidden until they choose to open it. Agreeing refers the person; disagreeing needs a reason and closes the case. |
| 🚶 **Health worker** | Owns the person from referral to treatment: collects the sample, records the result, starts treatment. Sends reminders that give nothing away. |
| 🧑‍💼 **Supervisor** | Gets every case whose deadline was missed. |
| 🏢 **Programme officer** | Sees the whole funnel, reopens lost cases, calibrates thresholds and manages staff. |

### Architecture

Everything is serverless on AWS in Mumbai (`ap-south-1`), so it costs a few dollars a month when idle and scales
with screening camps.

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
    reader -. nudge .-> notifier[Notifier Lambda]
    notifier -- "case changes,<br/>no personal data" --> jira[Jira Service<br/>Management app]
```

The database sits in private subnets with no internet route and IAM sign-in, and pauses when idle. Failed reads go to
a dead-letter queue; CloudWatch alarms, a dashboard and X-Ray tracing come with the stack. Full diagram and request
paths: [docs/architecture.md](docs/architecture.md).

| Layer | Built with |
|---|---|
| Web app | Plain JavaScript and CSS, no build step and no third-party code |
| API | Python 3.13, FastAPI, SQLAlchemy, Alembic, on AWS Lambda behind API Gateway |
| Database | Aurora Serverless v2 PostgreSQL 16 (SQLite for local development) |
| AI reader | TorchXRayVision DenseNet exported to ONNX, run with ONNX Runtime on Lambda (CPU), with a class activation heatmap |
| Sign-in | Amazon Cognito: hosted login with PKCE, optional authenticator-app MFA |
| Infrastructure | AWS CDK (Python): CloudFront, S3, EventBridge, SQS, SNS, CloudWatch, X-Ray |
| Quality | Ruff, strict mypy, pytest (SQLite and PostgreSQL), Playwright, CodeQL, pip-audit, Dependabot |

## 🚀 Quick start

```powershell
git clone https://github.com/Dupahar/followthrough.git
cd followthrough
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements\lambda-api.txt -r requirements\lambda-reader.txt
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m followthrough.demo        # synthetic demo data
.\.venv\Scripts\python.exe -m uvicorn followthrough.api:app --reload
```

Open http://127.0.0.1:8000 and pick a demo staff member. To score real uploads locally, export the model once (see
[docs/ai-reader.md](docs/ai-reader.md)). On macOS/Linux use `.venv/bin/python` in place of
`.\.venv\Scripts\python.exe`.

<details>
<summary><b>Run the checks CI runs</b></summary>

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest --cov

# Browser tests in headless Chromium
.\.venv\Scripts\python.exe -m pip install -e ".[e2e]"
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -m e2e tests\e2e
```

</details>

## 🧠 The model

The built-in reader is a general chest X-ray model (TorchXRayVision DenseNet-121), **not validated for TB**; it makes
the pipeline work end to end. The product is reader-agnostic: a site plugs in a TB-validated reader and calibrates its
own threshold.

For when partner hospitals share data, [`training/`](training/README.md) has everything to fine-tune a TB reader on a
single 8 GB GPU, so the data never leaves the machine:

- a [data request sheet](training/DATA_REQUEST.md) for hospitals, DICOM de-identification, and checks that catch
  duplicates, single-class sites and weak labels before any training
- patient-level splits that never move a patient between train and test
- fine-tuning with staged unfreezing, a hyperparameter sweep, and evaluation by site and patient group
- export to the deployed reader's format, checked against PyTorch

The design and what counts as good enough to pilot are in
[ADR 0006](docs/adr/0006-tb-reader-model-design.md). Research only: no data or weights are in this repository.

## 🔁 CI/CD

Every change goes through the same pipeline, and production only ever runs a commit that passed it:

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
- **Pushes to `main`** that pass CI deploy that exact commit to AWS, one at a time.
- The deploy role can only use the CDK deployment roles, read the stack, run migrations and call the API function;
  the AWS account ID is masked in the public logs.

To deploy from your own machine instead:

```powershell
.\.venv\Scripts\python.exe tools\deploy.py --demo
.\.venv\Scripts\python.exe tools\smoke_test.py
```

One command builds the Lambda packages (no Docker), deploys the CDK stack, prepares the database and loads demo data;
the smoke test then signs in as three demo users, uploads an X-ray and moves the case through every step on the live
system. Set-up, costs and removal: [docs/deployment.md](docs/deployment.md).

## 🔌 Integrations

| Integration | What it does | Status |
|---|---|---|
| 🎫 [Jira Service Management](integrations/jira-forge/README.md) | A Forge app: one request per case with its deadline, updated as the case moves; a Rovo agent summarises overdue cases. No personal data leaves Followthrough. | Code complete; needs a first deploy to an Atlassian site |
| 📞 [Voice agent](integrations/voice-agent/README.md) | A Twilio and Claude phone agent that books a consenting person's follow-up **without naming the disease**; every sentence passes the stigma filter before it is spoken. | Tested with a scripted model; needs a Twilio account for a real call |
| 🤖 [For AI agents](integrations/agent-api/README.md) | A [public page](https://d23j1qtcejejv0.cloudfront.net/agents.html) and a read-only MCP server: explain a triage decision, describe the workflow, summarise synthetic follow-through, check a message for stigma safety. No patient data. | Page live; MCP server tested, not deployed |
| 🩻 Partner AI readers | `POST /api/studies/{id}/ai-results` with the reader's score; each reader gets its own calibrated threshold. | Live |

## 📚 Documentation

| | |
|---|---|
| [One-page summary](docs/one-pager.md) | For screening programmes, hospitals and partners: the problem, what it does, what we are looking for |
| [Hackathon submissions](docs/hackathons/README.md) | Draft text, demo-video scripts and what is left for each entry |
| [Architecture](docs/architecture.md) | AWS components, request paths, design choices, scaling, data model |
| [Case workflow](docs/workflow.md) | States, owners, deadlines, escalation, triage rules, messages |
| [AI reader](docs/ai-reader.md) | The built-in model, preprocessing, quality checks, heatmaps, plugging in other readers |
| [Training a TB reader](training/README.md) | Data request for hospitals, checks, fine-tuning on a local GPU, evaluation, export |
| [API](docs/api.md) | Endpoints and permissions |
| [Deployment](docs/deployment.md) | Deploying, adding staff, alarm emails, costs, removal |
| [Runbook](docs/runbook.md) | Alarms, failed reads, rollbacks, routine operations |
| [Threat model](docs/threat-model.md) | Assets, trust boundaries, threats, controls and open gaps |
| [Decisions](docs/adr/README.md) | Architecture decision records |
| [Changelog](CHANGELOG.md) | What changed in each version |

<details>
<summary><b>Repository layout</b></summary>

```
src/followthrough/   workflow, triage, messages, reader, services, API, Lambda handlers
src/followthrough/migrations/   Alembic schema migrations
frontend/            web app (plain JavaScript and CSS, no build step, phone-friendly)
infra/               AWS CDK stacks: the app, and the GitHub deploy role
integrations/        Jira Service Management app, voice agent, agent-readable API
training/            fine-tuning a TB reader on partner data (research)
tools/               model export, Lambda build, deploy, add user, smoke test, replay failed reads, screenshots
tests/               unit, API, migration and runtime tests (SQLite and PostgreSQL); tests/e2e: browser tests
video/               the launch and walkthrough videos, built in code
docs/                architecture, workflow, reader, API, deployment, runbook, threat model, ADRs, screenshots
.github/workflows/   CI, deploy, CodeQL
```

</details>

## 🗺️ Roadmap

**Working today (v0.4)**

- [x] Screening intake, AI read with heatmap, automatic image-quality checks
- [x] Threshold calibration from a site's own data, with subgroup thresholds
- [x] Doctor's read with the AI result hidden until opened
- [x] Owners, deadlines, escalation, reopening lost cases
- [x] Stigma-safe message templates in English and Hindi (queued, not yet sent)
- [x] Audit trail, dashboard, phone-friendly web app
- [x] Cognito sign-in with optional MFA, alarms, tracing, backups, migrations
- [x] CI/CD with automatic deploys from `main`

**Next**

| When | What |
|---|---|
| **Dec 2026** | Jira Service Management app live on a real site; field interviews on realistic deadlines |
| **Jan 2027** | Voice reminders; agent-readable API; baseline TB reader on public data |
| **Feb 2027** | First pilot with an NGO or private screening network |
| **Before real patients** | A TB-validated AI reader, SMS after TRAI DLT registration, enforced MFA, a DPDP Act and CDSCO review, and the open items in the [threat model](docs/threat-model.md) |

## ⚠️ Limits

- The built-in AI reader is a general chest X-ray model, **not validated for TB**.
- Deadlines are placeholders until agreed with a TB programme.
- Messages are queued, not sent: SMS in India needs TRAI DLT registration.
- No real patient data until the items in the last roadmap row are done.

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please report security issues privately as described in
[SECURITY.md](SECURITY.md).

## 📄 License

[MIT](LICENSE). The demo reader uses the TorchXRayVision library and weights (Apache-2.0; Cohen et al., MIDL 2022).
No datasets or model weights are included in this repository.
