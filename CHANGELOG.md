# Changelog

All notable changes. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- GitHub Actions deploy workflow with a manual approval gate and a
  least-privilege OIDC role (opt-in; see docs/deployment.md).

### Changed
- The API function is capped at 50 concurrent instances (one database
  connection each) and the reader at 10, now that the account allows 1,000.
- `tools/deploy.py` works on Linux as well as Windows.

## [0.3.0] - 2026-12-11

### Added
- Threshold calibration: upload a site's validation data and get
  sensitivity and specificity with Wilson 95% confidence intervals at every
  threshold, AUC, an ROC curve, and recommended thresholds for everyone and
  for people aged 60+ or previously treated for TB, checked against the WHO
  targets. The officer reviews the suggestion before saving it as a new
  threshold version.
- Browser tests (Playwright, headless Chromium) for the doctor's read, the
  health worker's steps, calibration, page loads and HTML escaping; run in CI.
- Alembic schema migrations, run on every deploy; existing databases are
  adopted at the baseline revision ([ADR 0003](docs/adr/0003-alembic-migrations.md)).
- CloudWatch alarms (API errors, API 5xx, throttling, reader errors, failed
  reads) with an SNS topic and optional email subscription.
- Dead-letter queue for X-ray reads that fail after retrying, and
  `tools/replay_failed_reads.py` to list and replay them.
- Operations dashboard, API access logs, JSON application logs with one line
  per request, `X-Request-ID` on every response, and X-Ray tracing.
- Optional authenticator-app (TOTP) multi-factor sign-in.
- Database deletion protection, 14-day backups, PostgreSQL log export, and
  30-day recovery of overwritten images (bucket versioning).
- Quality gates in CI: Ruff lint and format, strict mypy, 85% coverage
  minimum, the full test suite on PostgreSQL 16, pip-audit, CodeQL and
  Dependabot.
- Runbook, threat model and architecture decision records.

### Fixed
- A duplicate S3 upload event no longer marks an already-read study as
  failed; repeated reader results are idempotent.

### Security
- Dependency audit: no known vulnerabilities in the pinned Lambda, CDK or
  development dependencies; pip upgraded past 12 advisories in the build
  environments.

## [0.2.0] - 2026-12-10

### Added
- Deployment to AWS (Mumbai): CloudFront, Cognito, API Gateway, Lambda,
  Aurora Serverless v2 and an S3-triggered ONNX reader.
- Built-in demo AI reader with quality checks and heatmaps.
- Live smoke test and demo data loader.

## [0.1.0] - 2026-12-10

### Added
- Case workflow with owners, deadlines, escalation and reopening.
- Site-calibrated, versioned thresholds per AI reader.
- Doctor's read with the AI result hidden until opened.
- Stigma-safe patient message templates in English and Hindi.
- Audit trail and follow-through dashboard.

[Unreleased]: https://github.com/Dupahar/followthrough/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Dupahar/followthrough/releases/tag/v0.3.0
