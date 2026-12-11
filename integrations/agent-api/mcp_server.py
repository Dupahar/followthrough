"""A read-only MCP server (Model Context Protocol, Streamable HTTP, stateless).

    uvicorn mcp_server:app --port 8090        (run from integrations/agent-api)

Any MCP-capable agent can connect to POST /mcp and call the tools in
tools.py. It keeps no sessions and no state, takes no credentials and reads
no database, so it is safe to expose publicly. ``handler`` runs the same
logic behind an AWS Lambda function URL.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from tools import TOOLS, ToolError

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "followthrough", "title": "Followthrough (read-only)", "version": "0.1.0"}
INSTRUCTIONS = (
    "Followthrough tracks people flagged by AI chest X-ray screening until they reach a confirmatory test and "
    "treatment. These tools explain its rules and summarise SYNTHETIC statistics. They are read-only and hold no "
    "patient data. Nothing here is medical advice."
)
MAX_BODY = 64 * 1024
_BY_NAME = {tool["name"]: tool for tool in TOOLS}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _validate(arguments: Any, schema: dict[str, Any]) -> dict[str, Any]:
    """Just enough JSON Schema for these tools: required, no extras, and basic types."""
    if not isinstance(arguments, dict):
        raise ToolError("arguments must be an object")
    properties = schema.get("properties", {})
    for name in schema.get("required", []):
        if name not in arguments:
            raise ToolError(f"missing argument: {name}")
    kinds = {"number": (int, float), "integer": (int,), "boolean": (bool,), "string": (str,)}
    for name, value in arguments.items():
        if name not in properties:
            raise ToolError(f"unknown argument: {name}")
        wanted = properties[name].get("type")
        if value is None:
            continue
        if wanted in ("number", "integer") and isinstance(value, bool):
            raise ToolError(f"{name} must be a {wanted}")
        if wanted in kinds and not isinstance(value, kinds[wanted]):
            raise ToolError(f"{name} must be a {wanted}")
        if "enum" in properties[name] and value not in properties[name]["enum"]:
            raise ToolError(f"{name} must be one of {properties[name]['enum']}")
    return arguments


def handle(message: Any) -> dict[str, Any] | None:
    """One JSON-RPC message in, one response out (None for notifications)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _error(message.get("id") if isinstance(message, dict) else None, -32600, "invalid request")
    method, request_id, params = message["method"], message.get("id"), message.get("params") or {}
    if "id" not in message:
        return None  # notifications (for example notifications/initialized) get no reply
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": INSTRUCTIONS,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        listed = [
            {
                "name": t["name"],
                "title": t["title"],
                "description": t["description"],
                "inputSchema": t["inputSchema"],
                "annotations": {
                    "readOnlyHint": True,
                    "destructiveHint": False,
                    "idempotentHint": True,
                    "openWorldHint": False,
                },
            }
            for t in TOOLS
        ]
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": listed}}
    if method == "tools/call":
        tool = _BY_NAME.get(params.get("name"))
        if tool is None:
            return _error(request_id, -32602, f"unknown tool: {params.get('name')!r}")
        try:
            result = tool["function"](**_validate(params.get("arguments") or {}, tool["inputSchema"]))
        except ToolError as exc:
            # A tool-level error the calling model can read and correct.
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            }
        text = json.dumps(result, ensure_ascii=False)
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"content": [{"type": "text", "text": text}], "structuredContent": result, "isError": False},
        }
    return _error(request_id, -32601, f"method not found: {method}")


def respond(method: str, body: bytes) -> tuple[int, dict[str, str], str]:
    """HTTP in, HTTP out: shared by the ASGI app and the Lambda handler."""
    headers = {"Content-Type": "application/json", "Cache-Control": "no-store"}
    if method == "GET":
        info = {
            "server": SERVER_INFO,
            "protocol": "Model Context Protocol (Streamable HTTP): POST JSON-RPC here",
            "tools": [t["name"] for t in TOOLS],
        }
        return 200, headers, json.dumps(info)
    if method != "POST":
        return 405, {**headers, "Allow": "GET, POST"}, json.dumps({"error": "POST JSON-RPC to this endpoint"})
    if len(body) > MAX_BODY:
        return 413, headers, json.dumps(_error(None, -32600, "request too large"))
    try:
        message = json.loads(body)
    except ValueError:
        return 400, headers, json.dumps(_error(None, -32700, "parse error"))
    if isinstance(message, list):
        return 400, headers, json.dumps(_error(None, -32600, "batches are not supported"))
    reply = handle(message)
    if reply is None:
        return 202, headers, ""
    return 200, headers, json.dumps(reply, ensure_ascii=False)


async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
    """Minimal ASGI app: one endpoint, /mcp."""
    if scope["type"] == "lifespan":  # nothing to start or stop
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    if scope["type"] != "http":
        return
    if scope["path"].rstrip("/") != "/mcp":
        status, headers, text = (
            404,
            {"Content-Type": "application/json"},
            json.dumps({"error": "the MCP endpoint is /mcp"}),
        )
    else:
        body = b""
        while True:
            event = await receive()
            body += event.get("body", b"")
            if len(body) > MAX_BODY or not event.get("more_body"):
                break
        status, headers, text = respond(scope["method"], body)
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        }
    )
    await send({"type": "http.response.body", "body": text.encode()})


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda function URL entry point."""
    raw = event.get("body") or ""
    body = base64.b64decode(raw) if event.get("isBase64Encoded") else raw.encode()
    method = event.get("requestContext", {}).get("http", {}).get("method", "POST")
    status, headers, text = respond(method, body)
    return {"statusCode": status, "headers": headers, "body": text}
