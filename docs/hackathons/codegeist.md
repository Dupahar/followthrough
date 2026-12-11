# Codegeist: Followthrough for Jira Service Management

**Status:** code complete and logic-tested; not yet deployed to an Atlassian site.

## Submission text

**Name:** Followthrough for Jira Service Management

**Tagline:** Nobody lost between an AI flag and treatment: every screening follow-up becomes a service-desk request with a deadline, and a Rovo agent chases the overdue ones.

**Inspiration**
AI can flag signs of TB on a chest X-ray in seconds. But in one programme in Bihar, 56% of people with presumptive TB never got the next test. Nobody owned the next step, deadlines slipped, and nobody noticed. That is not an AI problem. It is a service-management problem, and service desks already solve it for IT.

**What it does**
Followthrough is an open-source workflow that gives every flagged person a named owner and a deadline at every step. This Forge app brings those cases into Jira Service Management:

- Each follow-up case becomes one request, with the step it is waiting at, who owns that step, and the case's deadline as the due date.
- As the case moves (doctor's read, sample collected, result, treatment), the request is updated. Missed deadlines add a comment and an `ft-escalated` label; lost cases get `ft-lost`; closed cases are resolved.
- A Rovo agent, *Followthrough case desk*, answers "which cases are overdue?" with a summary grouped by step and clinic, and suggests the next action for each group.
- Requests hold **no personal data** and never name the disease: only a case number, the clinic, the step, the owner and the deadline. Staff open the case in Followthrough to act.

**How we built it**
- A Forge app (Node.js 22): a web trigger receives case changes, `@forge/kvs` maps cases to requests and stores a cursor, and the Jira Service Management and Jira REST APIs create, update, comment on and resolve requests.
- A Rovo agent with two actions over those requests (list overdue cases; look up one case).
- On the Followthrough side (serverless on AWS in Mumbai), the API has no internet access by design. A small notifier Lambda outside the VPC asks the API what changed since the app's cursor and posts it, after each X-ray read and every three hours.
- The receiver keeps the cursor, so a failed run is repeated safely: repeating a batch never creates a second request.

**Challenges**
- Keeping patient data out of Jira while keeping requests useful. The feed is built to carry no personal fields, and a test fails if a request summary or description ever names the disease, a test or a result.
- The API cannot reach the internet and the database sleeps when idle. The sync runs only when the database is awake anyway, so it costs almost nothing.
- Jira workflows differ between projects: to resolve a request the app finds whichever transition ends in a "done" status.

**Accomplishments**
A full path from an X-ray upload to a service-desk request, with privacy enforced by tests, and an agent that turns a queue into a to-do list for a programme officer.

**What we learned**
The hard part of AI screening is not the model; it is follow-through. Service-desk ideas (owners, SLAs, escalation, queues) transfer directly.

**What's next**
A pilot with a screening programme; two-way sync so a note in Jira reaches the case; SLA reports per clinic.

**Built with:** Forge, Jira Service Management, Rovo, Node.js, AWS Lambda, Python, FastAPI, PostgreSQL

**Links:** repository https://github.com/Dupahar/followthrough · app code `integrations/jira-forge` · live product https://d23j1qtcejejv0.cloudfront.net/

## Demo video script (under 5 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00 | The 56% animation from the launch video | In one programme, 56% of people flagged for TB never got the next test. Nobody owned the next step. |
| 0:20 | Followthrough: upload an X-ray as the doctor | Followthrough gives every flagged person an owner and a deadline. Watch a new screening. |
| 0:50 | Jira Service Management queue: the new request appears | Within moments it is a request in our service desk, with the deadline as its due date. No name, no diagnosis. |
| 1:30 | In Followthrough: doctor agrees; health worker records the sample. Run `jira_sync.py now`. Back in Jira: comments and updated summary | As the case moves, the request follows. |
| 2:20 | A lost case in Jira with `ft-lost`; the "Past deadline" queue | Missed deadlines are escalated and visible in a queue. |
| 2:50 | Rovo chat: "Which follow-up cases are overdue?" | The Rovo agent turns the queue into a plan: what is overdue, where, and what to do next. |
| 3:40 | Rovo: "What is the status of case 23?" | And answers about any single case. |
| 4:10 | Architecture diagram from the README | The API has no internet access, so a small notifier sends changes with no personal data. |
| 4:40 | Banner | Followthrough: nobody lost in between. |

## What only you can do

- [ ] Read the Codegeist rules while signed in (eligibility of an app whose product code began on 10 Dec; the hackathon period reportedly runs 27 Oct to 22 Dec and requires a Forge manifest with at least one module and use of Jira, Confluence, JSM, Bitbucket, Teamwork Graph or Rovo).
- [ ] Atlassian developer account and a site with Jira Service Management.
- [ ] Update Node.js to 22.23 or newer, install the Forge CLI, then follow `integrations/jira-forge/README.md` (register, deploy, install, web trigger, `jira_sync.py connect`).
- [ ] Fix whatever the first real deploy turns up: the app has never run against a live site.
- [ ] Record the video; get the installation link from `forge install`; submit on Devpost.
