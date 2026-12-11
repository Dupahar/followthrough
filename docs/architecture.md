# Architecture

Followthrough runs entirely on serverless AWS services in Mumbai
(`ap-south-1`), defined in [`infra/stack.py`](../infra/stack.py) with the AWS CDK.

```mermaid
flowchart LR
    user([Staff browser])

    subgraph edge[Edge]
        cf[CloudFront<br/>security headers]
    end

    subgraph web[Static web app]
        site[(S3: frontend<br/>private, OAC)]
    end

    subgraph auth[Sign-in]
        cognito[Cognito user pool<br/>hosted login, PKCE]
    end

    subgraph api[API]
        apigw[API Gateway HTTP API<br/>JWT authorizer, throttling]
        apifn[API Lambda<br/>FastAPI]
    end

    subgraph vpc[VPC, private subnets, no internet route]
        db[(Aurora Serverless v2<br/>PostgreSQL, IAM auth)]
    end

    subgraph imaging[Imaging]
        images[(S3: images<br/>private, encrypted)]
        reader[Reader Lambda<br/>ONNX Runtime]
    end

    sched[EventBridge<br/>every 3 hours]
    dlq[(SQS: failed reads)]
    ops[CloudWatch alarms,<br/>dashboard, X-Ray]
    sns[SNS: alarm topic]

    user --> cf
    cf -- "/*" --> site
    cf -- "/api/*" --> apigw
    user -. sign in .-> cognito
    apigw --> apifn
    apifn --> db
    user -- signed upload form --> images
    images -- "uploads/ event" --> reader
    reader -- heatmap --> images
    reader -- result --> apifn
    sched -- escalate --> apifn
    reader -. after retry .-> dlq
    ops --> sns
```

## Request paths

**Signing in.** The web app sends the user to the Cognito hosted login page
(authorization code flow with PKCE) and keeps the access token in session
storage. Every API call carries it as a bearer token.

**API calls.** CloudFront forwards `/api/*` to API Gateway, whose JWT
authorizer verifies the token. The API Lambda reads the `username` claim,
finds the matching staff record and limits every query to that person's
site. The acting user always comes from the token, never from the request.

**Uploading an X-ray.**

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API Lambda
    participant S as S3 images
    participant R as Reader Lambda
    participant D as Aurora

    B->>A: POST /api/studies/{id}/upload
    A->>D: reserve server-chosen key
    A-->>B: signed upload form (10 min, PNG/JPEG, 20 MB)
    B->>S: POST image
    S->>R: object created (uploads/)
    R->>S: read image, write heatmap
    R->>A: invoke: ai_result
    A->>D: triage, open case, audit event
    B->>A: poll GET /api/studies/{id}
    A-->>B: status read, case id
```

**Deadlines.** EventBridge invokes the API Lambda every three hours with an
internal `escalate` job, which escalates or marks lost every case past its
deadline. The job is idempotent.

## Design choices

| Choice | Why |
|---|---|
| API Lambda in a VPC with **no internet route** | It only needs the database. It signs S3 links locally and gets IAM database tokens locally, so no NAT gateway (~$35/month) or interface endpoints are needed. |
| Reader Lambda **outside** the VPC | It needs S3 and to invoke the API Lambda, not the database. The database stays reachable only from the API. |
| **Aurora Serverless v2** with auto-pause | Relational data with real constraints (one result per study, unique logins), and it scales to zero after 5 idle minutes. |
| **IAM database auth** | No application password to store or rotate. |
| **ONNX Runtime** instead of PyTorch | The model package is 153 MB instead of over 1 GB, fits a zip Lambda, and starts quickly. No GPU needed. |
| **Direct browser-to-S3 uploads** | Image bytes never pass through the API; signed forms enforce type, size and key. |
| Plain JavaScript front end | No build step, nothing to keep patched beyond the browser. |

## Operations

| Signal | Where |
|---|---|
| Logs | JSON from both functions; one line per API request with `request_id`, route, status and duration (no bodies) |
| Access logs | API Gateway, one JSON line per request with user, IP, status and latency |
| Tracing | X-Ray on both functions; every response carries `X-Request-ID` |
| Alarms | API errors, API 5xx, throttling, reader errors, failed reads; all notify one SNS topic |
| Dashboard | Requests, errors, latency p50/p95, reader duration, database capacity, failed reads |
| Recovery | Aurora backups for 14 days with deletion protection; images versioned for 30 days; failed reads kept 14 days for replay |

See the [runbook](runbook.md) for what to do when an alarm fires.

## Scaling

- Lambda, API Gateway, CloudFront and S3 scale automatically. The account
  allows 1,000 concurrent Lambda executions; the API function is capped at 50
  (one database connection each) and the reader at 10.
- Aurora scales from 0 to 4 capacity units; raise `serverless_v2_max_capacity`
  for heavier use. Each API Lambda instance holds one database connection;
  add RDS Proxy if concurrency grows into the hundreds.
- API Gateway is throttled to 20 requests/second (burst 50) by default.

## Data model

```mermaid
erDiagram
    SITE ||--o{ STAFF : employs
    SITE ||--o{ THRESHOLD_VERSION : sets
    SITE ||--o{ PERSON : registers
    PERSON ||--o{ STUDY : has
    STUDY ||--o| AI_RESULT : "scored by"
    STUDY ||--o| CASE : opens
    CASE ||--o{ CLINICIAN_READ : "decided in"
    CASE ||--o{ EVENT : "logged as"
    CASE ||--o{ MESSAGE : queues
    THRESHOLD_VERSION ||--o{ AI_RESULT : "applied in"
```

`EVENT` is append-only: every state change, assignment, escalation,
threshold change and queued message is recorded with who, when and why.
