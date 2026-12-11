# Operations runbook

What to do when something goes wrong in a deployed Followthrough stack. All
commands run from the repository root with AWS credentials for the account.
Resource names come from `build/cdk-outputs.json`, written by
`tools/deploy.py`.

## Where to look

| What | Where |
|---|---|
| Health at a glance | CloudWatch dashboard `Followthrough-<suffix>` (stack output `DashboardName`) |
| Alarms | CloudWatch alarms; notifications go to the SNS topic in output `AlarmTopicArn` |
| API errors | Log group of the API function: one JSON line per request (`request_id`, `route`, `status`, `duration_ms`) plus stack traces |
| Who called what | API access log group (`ApiAccessLogs`): request id, IP, user, status, latency |
| X-ray reads | Log group of the reader function; failed reads on the `FailedReads` queue |
| Traces | AWS X-Ray, both functions |
| Database | Aurora `postgresql` log group; `ServerlessDatabaseCapacity` metric (0 means paused) |

Every API response carries an `X-Request-ID` header. Ask the user for it and
search the API log group for that id: it matches the access log line, the
application log line and the X-Ray trace.

To receive alarm emails, deploy once with your address (AWS sends a
confirmation email first):

```powershell
cd infra
npx aws-cdk@2.1150.0 deploy Followthrough -c alarm_email=ops@example.org
```

Later deploys through `tools\deploy.py` keep the subscription only if the
address is passed again, so add `"alarm_email": "..."` to the `context` block
of `infra/cdk.json` on the machine that deploys (do not commit it).

## Alarms

### `ApiErrors` or `Api5xx`

1. Open the API log group, filter `"level": "ERROR"` or `status = 5*`, and read
   the newest stack trace.
2. **Database timeouts right after a quiet period** are the database resuming
   from pause (about 15 s). They clear on their own; if they recur, raise the
   minimum capacity above 0 in `infra/stack.py` (costs about $1.70 a day per
   0.5 unit).
3. **`password authentication failed for user "ft_app"`**: the IAM grant or
   the database role is missing. Re-run `tools\deploy.py --skip-build --skip-cdk`,
   which recreates the role idempotently.
4. **A bad release**: roll back by checking out the previous good commit and
   running `tools\deploy.py`. Migrations only move forward, so a release that
   added a migration needs a new fix-forward release rather than a rollback.

### `ApiThrottles`

The API function reached its cap of 50 concurrent instances. API Gateway
already limits clients to 20 requests per second, so this usually means
requests have become slow (often the database resuming, or a slow query)
rather than more numerous. Check the latency graph on the dashboard first.

If the load is real, raise `reserved_concurrent_executions` for the API
function in `infra/stack.py`, keeping it under Aurora's connection limit (or
add RDS Proxy), and raise the database's maximum capacity to match. The
account allows 1,000 concurrent executions in total:

```powershell
aws lambda get-account-settings --region ap-south-1 --query AccountLimit.ConcurrentExecutions
```

### `ReaderErrors` or `FailedReads`

A read that fails inside the model (bad image, quality problem) is recorded on
the study as failed and the radiographer sees "re-take". These alarms mean
something else failed, usually the hand-off to the API (database paused or
unreachable). The original upload event is kept on the `FailedReads` queue for
14 days.

```powershell
.\.venv\Scripts\python.exe tools\replay_failed_reads.py           # list
.\.venv\Scripts\python.exe tools\replay_failed_reads.py --replay  # re-run and clear
```

Replaying is safe: a result for an image that has since been replaced by a
newer upload is refused, and a study that already has a case is not read
twice.

## Routine tasks

| Task | How |
|---|---|
| Deploy a change | `tools\deploy.py`, then `tools\smoke_test.py` |
| Database schema | Migrations run on every deploy (the `migrate` job); see [ADR 0003](adr/0003-alembic-migrations.md) |
| New migration | Change `models.py`, then `python -m followthrough.migrate revision "what changed"` and review the generated file |
| Add a staff member | `tools\add_user.py` (see [deployment](deployment.md)) |
| Disable a staff member | Set `active = false` on the staff record and disable the Cognito user: `aws cognito-idp admin-disable-user --user-pool-id <UserPoolId> --username <login>` |
| Rotate the database admin secret | Secrets Manager rotation on the cluster secret; the app does not use it |
| Restore the database | Aurora point-in-time restore (14 days) to a new cluster, then point `FOLLOWTHROUGH_DB_HOST` at it |
| Recover an overwritten image | The images bucket is versioned; old versions are kept 30 days |

## Removing the stack

The database has deletion protection. Turn it off first, then destroy:

```powershell
cd infra
npx aws-cdk@2.1150.0 deploy Followthrough -c allow_destroy=true
npx aws-cdk@2.1150.0 destroy Followthrough
```

The images bucket is retained and the database leaves a final snapshot.
