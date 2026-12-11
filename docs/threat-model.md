# Threat model

Scope: the deployed AWS stack and the web app, as of v0.3. Method: STRIDE
over the data flows in [architecture.md](architecture.md). Status column:
**done** (in place and tested), **partial**, or **gap** (open, tracked
below).

## Assets

| Asset | Why it matters |
|---|---|
| Chest X-rays and heatmaps | Health data; identifiable when linked to a person |
| Person records (name, age, phone, prior TB) | Personal and sensitive data under India's DPDP Act |
| Case history and audit trail | Clinical decisions; must be complete and unaltered |
| Staff accounts | Can read and change any record at their site |
| Thresholds | A wrong threshold silently misses or over-flags people |

## Trust boundaries

1. Browser to CloudFront (internet).
2. CloudFront to API Gateway (Cognito JWT checked here).
3. API Lambda to Aurora (private subnets, IAM auth).
4. Browser to S3 (signed upload forms and view links).
5. S3 to reader Lambda to API Lambda (internal invoke).
6. Deploy machine to AWS (administrator credentials).

## Threats and controls

| # | STRIDE | Threat | Control | Status |
|---|---|---|---|---|
| T1 | Spoofing | Someone calls the API as a staff member | Cognito sign-in, no self sign-up; API Gateway verifies the access token; the API takes identity only from the verified claims | done |
| T2 | Spoofing | Stolen password | 12+ character policy; optional TOTP MFA | partial: MFA not yet enforced |
| T3 | Spoofing | Dev sign-in mode (`X-Staff-Id`) reachable in production | The stack sets `FOLLOWTHROUGH_AUTH=jwt`; settings refuse unknown modes | done |
| T4 | Tampering | Staff at site A change site B's records | Every query is scoped to the caller's site; other sites return "not found" (tested) | done |
| T5 | Tampering | Upload overwrites another study's image or a heatmap | Server-chosen keys checked against a strict pattern; signed form fixes key, type and size | done |
| T6 | Tampering | Late or duplicate reader result attaches to the wrong image | Result must match the study's current upload key; duplicates are idempotent | done |
| T7 | Tampering | Threshold changed silently | Thresholds are versioned, never edited in place, with who and why; each case records the version used | done |
| T8 | Repudiation | Someone denies a clinical decision | Append-only audit events per case with actor and time; API access logs with user and request id | done |
| T9 | Information disclosure | Patient data in SMS or WhatsApp text | Messages checked to never name the disease, test, body part or result, including filled-in values | done |
| T10 | Information disclosure | Image links shared or leaked | Private bucket; 10-minute signed links; no public access | done |
| T11 | Information disclosure | Database reachable from the internet | Isolated subnets, no NAT, security group only from the API function, IAM auth, TLS with the RDS CA | done |
| T12 | Information disclosure | Patient data in logs | Request logs carry method, route, status and timing only; no bodies | done |
| T13 | Information disclosure | Cross-site scripting steals tokens | Strict CSP (`script-src 'self'`), output escaping in the web app, no third-party scripts | done |
| T14 | Information disclosure | Clickjacking, referrer leaks | `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` | done |
| T15 | Denial of service | Request floods | API Gateway throttling (20 rps, burst 50); CloudFront in front | partial: no WAF |
| T16 | Denial of service | Large or malformed images | 20 MB limit in the signed form; reader validates decode and size; failures recorded on the study | done |
| T17 | Denial of service | Lambda concurrency exhausted | Account quota 1,000; API capped at 50 and reader at 10 so neither starves the other or the database; throttle alarm | done |
| T18 | Elevation of privilege | A role performs another role's action | Role checks on every endpoint and every workflow transition (tested) | done |
| T19 | Elevation of privilege | Reader Lambda abused to reach the database | Reader has no VPC or database access; it can only invoke the API function with internal jobs | done |
| T20 | Elevation of privilege | Compromised dependency | Pinned versions, pip-audit in CI, Dependabot, CodeQL | done |
| T21 | Elevation of privilege | Deploy credentials leaked | GitHub OIDC deploy role: one-hour credentials, trusted only for the `production` environment (restricted to `main`; deploys only commits that passed CI), limited to the CDK roles and the stack's own resources | partial: ready, set-up pending |

## Open gaps before real patient data

1. Enforce MFA for every staff account (T2).
2. AWS WAF with managed rules and rate limits in front of CloudFront (T15),
   about $8 a month.
3. Switch deploys to the GitHub workflow (set up the OIDC role and the
   `production` environment) and retire administrator deploys (T21).
4. Data residency: keep everything in `ap-south-1` (already the case) and
   document it for the DPDP Act.
5. A legal and regulatory review (DPDP Act consent and retention, CDSCO
   guidance on medical device software).
6. A penetration test by an independent party.
