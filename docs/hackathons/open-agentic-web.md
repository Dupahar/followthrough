# Open Agentic Web: Followthrough for AI agents

**Status:** a read-only MCP server and `llms.txt` are built and tested. **The event's rules and technical spec have not been confirmed**: a search found no official page, only the phrase in use by the NANDA project. Confirm the event and its spec before relying on this draft; the entry may need an adapter for the event's own registry or protocol.

## Submission text (draft)

**Name:** Followthrough for agents

**Tagline:** Let any AI agent ask how a TB screening follow-up works, and where people drop off, without touching patient data.

**Inspiration**
Screening programmes, donors and researchers increasingly work through AI agents. Health software usually answers them with either nothing or far too much. We wanted a public, safe, read-only door.

**What it does**
A Model Context Protocol server with four tools:

- `explain_triage`: given an AI reader's score and a site's thresholds, say whether a person is flagged, which threshold applied (including lower thresholds for people aged 60+ or previously treated) and why.
- `describe_workflow`: every step after a flag, who owns it, the deadline and how missed deadlines escalate.
- `follow_through_summary`: the funnel from flag to treatment, the largest drop and overdue counts, for a synthetic district.
- `check_message`: whether a reminder would reveal health information to someone reading a patient's phone, in English and Hindi.

Plus `llms.txt` on the product site pointing agents to the right places.

**How we built it**
A stateless MCP server (Streamable HTTP) in plain Python with no framework, sharing the product's real triage and workflow code, so answers match what the product does. It also runs behind an AWS Lambda function URL.

**Why it is safe**
Every tool is read-only and annotated as such. Nothing reads the database: tools compute from published rules and a fixed synthetic dataset, and a test fails if the tools module ever imports the data layer. Inputs are validated; unknown tools and arguments are refused.

**What's next**
Aggregate, privacy-reviewed statistics from real pilots; registration in agent directories; an agent that drafts a district's weekly follow-up report.

**Built with:** Model Context Protocol, Python, AWS Lambda

**Links:** repository https://github.com/Dupahar/followthrough · code `integrations/agent-api`

## What only you can do

- [ ] Find the official event page and rules; confirm the deadline (planned as 11 Jan 2027), whether existing work is allowed, and what protocol or registry an entry must use.
- [ ] If it requires a public endpoint, deploy `mcp_server.handler` behind a Lambda function URL with a low reserved concurrency (it is not in the main stack on purpose), or host it anywhere that runs Python.
- [ ] Record a short video of an agent calling the four tools; submit.
