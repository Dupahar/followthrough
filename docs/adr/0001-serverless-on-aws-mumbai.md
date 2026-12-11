# 0001. Serverless on AWS in Mumbai

**Status:** Accepted, December 2026

## Context

Pilot sites screen in bursts (camps of a few hundred people a day) and are
otherwise idle. The team has no operations staff and a budget of a few
dollars a month. Health data of Indian patients should stay in India.

## Decision

Run everything in `ap-south-1` on managed, scale-to-zero services:
CloudFront and S3 for the web app, Cognito for sign-in, an HTTP API with
Lambda for the API, Aurora Serverless v2 PostgreSQL with a 0-capacity
minimum and auto-pause, and an S3-triggered Lambda for the AI reader. The
whole stack is one CDK app deployed by one script.

## Consequences

- Idle cost is about $1–3 a month, mostly database storage.
- The first request after five idle minutes waits about 15 s while Aurora
  resumes. Acceptable for a pilot; raising the minimum capacity removes it.
- Lambda concurrency is an account-level limit (raised to 1,000 on this
  account). Each API instance holds one database connection, and the API
  function is capped at 50 concurrent instances to stay under Aurora's
  connection limit; the reader is capped at 10 to bound cost.
- No servers or containers to patch.
