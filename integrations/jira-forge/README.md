# Followthrough for Jira Service Management

A [Forge](https://developer.atlassian.com/platform/forge/) app that puts
every screening follow-up case in front of the team that already lives in
Jira.

- **One request per case.** When a chest X-ray is flagged, a request appears
  in your service desk with the step it is waiting at, who owns that step and
  the deadline as its due date. As the case moves, the request is updated;
  when it closes, the request is resolved.
- **Escalations are visible.** A missed deadline adds a comment and the
  `ft-escalated` label; a lost case gets `ft-lost`. Build queues and SLAs on
  the due date and those labels.
- **A Rovo agent**, *Followthrough case desk*, answers "which cases are
  overdue?" with a grouped summary and a suggested next action.
- **No personal data leaves Followthrough.** A request holds the case
  number, the clinic, the step, the owner and the deadline. No name, age,
  phone, score or result, and never the name of the disease. People open the
  case in Followthrough to act on it.

```
X-ray read / deadline check
        │
        ▼
Notifier Lambda ──(case changes, no personal data, shared secret)──▶ Forge web trigger
  (outside the VPC)                                                     │
        ▲                                                               ▼
        └── asks the API Lambda what changed                Jira Service Management request
            since the app's cursor                          + Rovo agent over those requests
```

The Forge app stores a cursor (the last change it processed), so a failed
run is simply repeated; repeating a batch never creates a second request.

## Set-up

You need: an Atlassian site with Jira Service Management, the
[Forge CLI](https://developer.atlassian.com/platform/forge/getting-started/)
(Node.js 22.23 or newer), and Followthrough deployed.

```bash
cd integrations/jira-forge
npm install
forge login
forge register            # writes your own app id into manifest.yml
forge deploy
forge install             # choose Jira and your site
forge webtrigger create   # choose "followthrough-sync"; copy the URL it prints
```

Find the service desk and request type the requests should use. In your
browser, signed in to the site:

- `https://YOUR-SITE.atlassian.net/rest/servicedeskapi/servicedesk` lists
  service desks with their `id`.
- `https://YOUR-SITE.atlassian.net/rest/servicedeskapi/servicedesk/ID/requesttype`
  lists that desk's request types with their `id`. Pick one whose form needs
  only a summary and description (create a "Follow-up case" type if none fits).

Then, from the Followthrough repository with AWS credentials:

```powershell
.\.venv\Scripts\python.exe tools\jira_sync.py connect --url <WEBTRIGGER_URL> --service-desk <ID> --request-type <ID>
```

It prints two commands: one `forge variables set --encrypt FOLLOWTHROUGH_SECRET ...`
(run it here, then `forge deploy` again), and one `jira_sync.py configure ...`.
Finally:

```powershell
.\.venv\Scripts\python.exe tools\jira_sync.py now     # first sync: creates a request for every open case
```

After that it runs by itself: after each X-ray read and every three hours.
Doctor and health-worker actions between those times reach Jira on the next
run; `jira_sync.py now` forces one.

## SLAs and queues

Jira's SLA goals are configured by a project admin, not by apps. Two that
work well with what this app sets:

- **Queue "Past deadline":** `labels = followthrough AND statusCategory != Done AND duedate < now()`
- **Queue "Escalated or lost":** `labels in (ft-escalated, ft-lost) AND statusCategory != Done`
- **SLA "Time to resolution"** with the calendar your clinics work to; the
  due date on each request is the case's own deadline in Followthrough.

## Using the agent

Open Rovo chat, choose **Followthrough case desk**, and ask:

- "Which follow-up cases are overdue?"
- "Summarise lost and escalated cases by clinic"
- "What is the status of case 23?"

It reads only what the requests hold, so it cannot reveal patient details.

## Development

```bash
npm test        # the ticket logic, with Jira and storage faked; no account needed
forge lint
forge tunnel    # run against your site with live logs
```

`src/core.js` is the logic (testable anywhere); `src/index.js` wires in the
real Jira REST API and Forge storage. The sender is
`src/followthrough/aws/notifier_handler.py` in the main repository.

## Limits

- Not yet run against a live Atlassian site: the logic is tested, the Jira
  calls follow the documented REST API, and the first `forge deploy` is the
  real test.
- Changes made in Jira do not flow back: Followthrough is the source of
  truth, and closing a request does not close a case.
- Updates are near-real-time for new flags and up to three hours behind for
  other changes, by design: the API has no internet access and the database
  sleeps when idle.
- Prototype with synthetic data. Before real use, review where the Atlassian
  site stores data and who can see the service desk.
