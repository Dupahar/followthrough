"""The read-only MCP server for other AI agents."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations" / "agent-api"))

import mcp_server

import tools


def rpc(method, params=None, request_id=1):
    message = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    status, _, text = mcp_server.respond("POST", json.dumps(message).encode())
    return status, json.loads(text) if text else None


def call(name, **arguments):
    _, reply = rpc("tools/call", {"name": name, "arguments": arguments})
    return reply["result"]


def test_handshake_lists_read_only_tools():
    status, reply = rpc(
        "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
    )
    assert status == 200 and reply["result"]["protocolVersion"] == "2025-06-18"
    assert reply["result"]["capabilities"] == {"tools": {"listChanged": False}}
    # An unknown version is answered with one the server does support.
    assert rpc("initialize", {"protocolVersion": "1999-01-01"})[1]["result"]["protocolVersion"] == "2025-06-18"
    # Notifications get no body.
    status, _, text = mcp_server.respond(
        "POST", json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode()
    )
    assert (status, text) == (202, "")
    listed = rpc("tools/list")[1]["result"]["tools"]
    assert [t["name"] for t in listed] == [
        "explain_triage",
        "describe_workflow",
        "follow_through_summary",
        "check_message",
    ]
    assert all(t["annotations"]["readOnlyHint"] and not t["annotations"]["destructiveHint"] for t in listed)
    assert all("function" not in t for t in listed)


def test_explain_triage_uses_the_products_own_rules():
    flagged = call("explain_triage", score=0.5, base_threshold=0.6, age_years=64, age_60_plus_threshold=0.45)
    assert not flagged["isError"]
    data = flagged["structuredContent"]
    assert data["outcome"] == "flagged" and data["threshold_used"] == 0.45 and data["rules_applied"] == ["age_60_plus"]
    assert data["next_owner"] == "doctor" and data["deadline_hours"] == 24 and "aged 60+" in data["explanation"]
    assert json.loads(flagged["content"][0]["text"]) == data
    # The same score for a younger person is below the base threshold.
    assert (
        call("explain_triage", score=0.5, base_threshold=0.6, age_years=30)["structuredContent"]["outcome"] == "routine"
    )
    retake = call("explain_triage", score=0.9, base_threshold=0.6, image_quality_ok=False)["structuredContent"]
    assert retake["outcome"] == "rejected_quality" and retake["next_owner"] == "radiographer"


def test_bad_arguments_are_tool_errors_the_caller_can_read():
    for arguments, message in [
        ({"score": 1.5, "base_threshold": 0.6}, "between 0 and 1"),
        ({"base_threshold": 0.6}, "missing argument: score"),
        ({"score": 0.5, "base_threshold": 0.6, "drop_table": True}, "unknown argument"),
        ({"score": "high", "base_threshold": 0.6}, "score must be a number"),
        ({"score": True, "base_threshold": 0.6}, "score must be a number"),
    ]:
        result = call("explain_triage", **arguments)
        assert result["isError"] and message in result["content"][0]["text"], arguments
    assert call("follow_through_summary", site="Nowhere")["isError"]
    assert rpc("tools/call", {"name": "delete_everything", "arguments": {}})[1]["error"]["code"] == -32602
    assert rpc("resources/list")[1]["error"]["code"] == -32601


def test_workflow_and_summary_are_consistent():
    workflow = call("describe_workflow")["structuredContent"]
    by_step = {s["step"]: s for s in workflow["steps"]}
    assert by_step["flagged"]["owner"] == "doctor" and by_step["lost"]["owner"] == "programme_officer"
    assert {"action": "agree", "leads_to": "referred", "outcome": None} in by_step["flagged"]["actions"]
    summary = call("follow_through_summary")["structuredContent"]
    assert "SYNTHETIC" in summary["data"] and summary["funnel"][0] == {
        "step": "flagged",
        "people": 530,
        "share_of_flagged": 1.0,
    }
    people = [step["people"] for step in summary["funnel"]]
    assert people == sorted(people, reverse=True)  # nobody reaches a later step without the earlier one
    one = call("follow_through_summary", site="riverside clinic")["structuredContent"]
    assert one["scope"] == "Riverside Clinic" and one["lost"] == 21


def test_check_message_finds_revealing_terms_in_english_and_hindi():
    assert call("check_message", text="Please visit Room 4 on Monday for your follow-up appointment.")[
        "structuredContent"
    ]["safe_to_send"]
    unsafe = call("check_message", text="Your TB test result is ready. आपकी टीबी रिपोर्ट।")["structuredContent"]
    assert not unsafe["safe_to_send"] and {"tb", "result", "टीबी"} <= set(unsafe["revealing_terms"])


def test_no_tool_reads_the_database_or_exposes_people():
    source = Path(tools.__file__).read_text(encoding="utf-8")
    assert "sqlalchemy" not in source and "services" not in source and "Session" not in source


def test_http_edges_and_the_lambda_entry_point():
    assert mcp_server.respond("POST", b"{not json")[0] == 400
    assert mcp_server.respond("POST", b"[]")[0] == 400
    assert mcp_server.respond("DELETE", b"")[0] == 405
    assert mcp_server.respond("POST", b"x" * (mcp_server.MAX_BODY + 1))[0] == 413
    assert json.loads(mcp_server.respond("GET", b"")[2])["tools"][0] == "explain_triage"
    event = {
        "requestContext": {"http": {"method": "POST"}},
        "body": json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}),
    }
    out = mcp_server.handler(event, None)
    assert out["statusCode"] == 200 and json.loads(out["body"]) == {"jsonrpc": "2.0", "id": 7, "result": {}}


@pytest.mark.parametrize(("path", "status"), [("/mcp", 200), ("/mcp/", 200), ("/admin", 404)])
def test_asgi_app_serves_only_the_mcp_path(path, status):
    from starlette.testclient import TestClient

    with TestClient(mcp_server.app) as client:
        response = client.post(path, json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert response.status_code == status
