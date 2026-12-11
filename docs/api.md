# API

All endpoints are under `/api` and need a signed-in user (except
`/api/health`). The signed-in user's site scopes every request. When running
locally, interactive docs are at http://127.0.0.1:8000/api/docs (on AWS the
same path sits behind sign-in, so use this page instead).

| Method | Path | Who | What |
|---|---|---|---|
| GET | `/api/health` | anyone | Liveness check |
| GET | `/api/me` | any staff | Who am I, which site |
| GET | `/api/tasks` | any staff | Open cases waiting on me, soonest deadline first |
| GET | `/api/cases?state=` | any staff | Cases at my site |
| GET | `/api/cases/{id}` | any staff | Case detail: person, image and heatmap links, AI result, reads, messages, history |
| POST | `/api/cases/{id}/read` | doctor | `{decision: agree\|disagree, ai_shown_first, reason}` |
| POST | `/api/cases/{id}/assign` | owner role, supervisor, programme officer | `{assignee_id}` |
| POST | `/api/cases/{id}/actions` | owner role, supervisor, programme officer | `{action, note}`: `sample_collected`, `result_positive`, `result_negative`, `treatment_started`, `declined`, `transferred`, `retake`, `reopen` |
| GET | `/api/message-templates` | any staff | Template ids and their fields |
| POST | `/api/cases/{id}/messages` | any staff | Queue a neutral message (needs consent and phone) |
| GET | `/api/persons?q=` | any staff | Search people at my site |
| POST | `/api/persons` | radiographer, doctor, health worker, supervisor | Register a person |
| POST | `/api/studies` | radiographer, doctor | Create a study for a person |
| GET | `/api/studies/{id}` | any staff | Upload/read status and case id |
| POST | `/api/studies/{id}/upload` | radiographer, doctor | Signed upload form for the image |
| POST | `/api/studies/{id}/ai-results` | programme officer | Post a partner reader's score. An optional `heatmap_uri` must be a key under `heatmaps/{site}/{study}/` |
| GET | `/api/funnel` | any staff | Counts at each step for the dashboard |
| GET/POST | `/api/thresholds` | read: any staff; set: doctor, supervisor, programme officer | Threshold versions per reader |
| POST | `/api/thresholds/calibrate` | doctor, supervisor, programme officer | Analyse validation data (CSV of score and confirmed result, optional age and prior TB): sensitivity and specificity with 95% CIs at every threshold, AUC, recommended thresholds for everyone, age 60+ and prior TB. Saves nothing |
| GET/POST | `/api/staff` | read: any staff; add: supervisor, programme officer (only a programme officer can add supervisors or programme officers) | Staff at my site |
| POST | `/api/jobs/escalate` | programme officer | Run the deadline check now |

Errors return `{"detail": "..."}` with 401 (not signed in), 403 (not
allowed), 404 (not found or another site's), 409 (not allowed in the current
state, or a duplicate) or 422 (invalid input).

## Internal jobs

The API Lambda also accepts direct invocations (not reachable through API
Gateway) with a `followthrough_internal` key: `migrate`, `escalate`,
`ai_result`, `study_failed`, `bootstrap` and `seed_demo`. They are used by
the reader Lambda, the schedule and the deploy tools.
