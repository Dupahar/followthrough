# Open Agentic Web: Followthrough for AI agents

**Status:** a public agent page, a read-only MCP server and `llms.txt` are built and tested, and the page is live: https://d23j1qtcejejv0.cloudfront.net/agents.html. A demo video is recorded.

**The event** is Cognizant's Open Agentic Web Challenge on Devpost (https://cognizant-agenticweb.devpost.com/), closing 11 January 2027 (a search result quoting the Devpost page gives 8:00 am PST). From the official announcements: entries are "publicly accessible, interconnected agentic websites" or the technologies and standards behind them; **no particular protocol is required**; it is open worldwide; the prize fund is $13,000. A search result quoting Devpost says the video must be under two minutes and show the project running in a browser. The Devpost rules page itself could not be read automatically: **read it while signed in** for the newness rule, team rules and the exact deliverables.

## Submission text (draft)

**Name:** Followthrough for agents

**Tagline:** Let any AI agent ask how a TB screening follow-up works, and where people drop off, without touching patient data.

**Inspiration**
Screening programmes, donors and researchers increasingly work through AI agents. Health software usually answers them with either nothing or far too much. We wanted a public, safe, read-only door.

**What it does**
A public page on the Followthrough site, usable by people and by AI agents browsing for them, with four read-only tools. The same tools are also a Model Context Protocol server:

- `explain_triage`: given an AI reader's score and a site's thresholds, say whether a person is flagged, which threshold applied (including lower thresholds for people aged 60+ or previously treated) and why.
- `describe_workflow`: every step after a flag, who owns it, the deadline and how missed deadlines escalate.
- `follow_through_summary`: the funnel from flag to treatment, the largest drop and overdue counts, for a synthetic district.
- `check_message`: whether a reminder would reveal health information to someone reading a patient's phone, in English and Hindi.

Where a browser lets sites offer tools to its agent (WebMCP), the page registers them automatically. The tool definitions and every rule are also published as one JSON file, and `llms.txt` points agents to the right places.

**How we built it**
The page runs entirely in the browser: plain HTML and JavaScript, no server calls. Its rules are generated from the product's Python source, and a test runs the browser code and the Python code on the same inputs and requires identical answers. The MCP server (Streamable HTTP, plain Python, stateless) shares the same code.

**Why it is safe**
Every tool is read-only and annotated as such. Nothing reads the database: tools compute from published rules and a fixed synthetic dataset, and a test fails if the tools module ever imports the data layer. Inputs are validated; unknown tools and arguments are refused.

**What's next**
Aggregate, privacy-reviewed statistics from real pilots; registration in agent directories; an agent that drafts a district's weekly follow-up report.

**Built with:** Model Context Protocol, Python, AWS Lambda

**Links:** repository https://github.com/Dupahar/followthrough · code `integrations/agent-api`

## What only you can do

- [ ] Read the Devpost rules while signed in: whether work begun on 10 Dec 2026 is allowed, team rules, and the exact deliverables.
- [ ] Optional: "interconnected" is part of the brief. Consider registering the page in an agent index (the announcements mention MIT NANDA's index and Cognizant's Neuro SAN as starting points, neither required).
- [ ] Optional: deploy the MCP server publicly (`mcp_server.handler` behind a Lambda function URL with a low reserved concurrency).
- [x] A demo video is recorded: [`docs/launch-video/Followthrough_Agent_Page_Demo.mp4`](../launch-video/Followthrough_Agent_Page_Demo.mp4) (97 seconds, the live page in a real browser, captions and a synthetic voice). Re-record it with `video/agent-demo/record.py`, or replace it with your own, ideally showing an agent using the tools.
- [ ] Upload the video where Devpost accepts it (YouTube or Vimeo) and submit.
