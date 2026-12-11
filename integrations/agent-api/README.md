# Followthrough for AI agents

A read-only [Model Context Protocol](https://modelcontextprotocol.io) server:
any MCP-capable agent can ask Followthrough how its rules work and get
synthetic follow-through statistics, with no account and no patient data.

| Tool | What an agent can ask |
|---|---|
| `explain_triage` | "A reader scored 0.5, the site's threshold is 0.6 and the person is 64. Is that flagged, and why?" Uses the product's own triage rules, including the lower thresholds for people aged 60+ or previously treated. |
| `describe_workflow` | "What happens after a flag?" Every step, who owns it, the default deadline, the actions available and how missed deadlines escalate. |
| `follow_through_summary` | "Where do people drop off?" The funnel from flag to treatment, the largest drop, lost and overdue counts, for a **synthetic** demo district or one of its sites. |
| `check_message` | "Is this reminder safe to send?" Finds terms that would reveal health information to someone reading a patient's phone, in English and Hindi. |

## The public page

https://d23j1qtcejejv0.cloudfront.net/agents.html offers the same four tools
to people, and to an in-browser agent where the browser supports page tools
(WebMCP). It runs entirely in the browser (`frontend/agents.html`,
`agents.js`, `agent-tools.js`) on `frontend/agent-data.json`, which
`tools/build_agent_data.py` generates from the Python source. A test runs the
browser code and the Python code on the same inputs and requires identical
answers.

## Why it is safe to expose

- **Read-only.** Every tool is annotated read-only; none can change anything.
- **No patient data.** The tools compute from published rules and a fixed
  synthetic dataset. Nothing reads the database (a test enforces it).
- **No credentials** to steal, and no state between requests.
- **Strict inputs.** Unknown tools and unknown or wrongly typed arguments are
  refused with an error the calling model can read and correct.

## Run it

```bash
cd integrations/agent-api
pip install -e ../.. uvicorn
uvicorn mcp_server:app --port 8090
```

Try it by hand:

```bash
curl -s localhost:8090/mcp -H 'content-type: application/json' -d '{
  "jsonrpc":"2.0","id":1,"method":"tools/call",
  "params":{"name":"explain_triage","arguments":{"score":0.5,"base_threshold":0.6,"age_years":64,"age_60_plus_threshold":0.45}}}'
```

Connect an agent: point any MCP client at `http://localhost:8090/mcp`
(Streamable HTTP). For example, in Claude Code:
`claude mcp add --transport http followthrough http://localhost:8090/mcp`.

## Deploy (optional)

`mcp_server.handler` is an AWS Lambda function URL entry point. It needs no
VPC, database or secrets. Because a function URL is public, give the function
a low reserved concurrency so traffic cannot run up a bill. It is **not
deployed** as part of the main stack.

## Status

Tested (10 tests): the MCP handshake, tool listing, each tool, input
validation, HTTP edge cases and the Lambda entry point. Protocol versions
2025-06-18, 2025-03-26 and 2024-11-05. Not yet deployed to a public address,
and not checked against the rules of any particular hackathon.
