"""The booking call: dialogue rules, the safety filter and the Twilio relay (no Twilio or model needed)."""

import base64
import hashlib
import hmac
import json
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations" / "voice-agent"))

import agent as voice
import server
from fake_llm import ScriptedLLM

CONTEXT = voice.CallContext(
    case_id=23,
    first_name="Asha",
    clinic="City Health Centre",
    place="Room 4",
    clinic_phone="0191 555 0100",
    slots=(voice.Slot("mon10", "Monday at 10 in the morning"), voice.Slot("tue4", "Tuesday at 4 in the afternoon")),
)


class Replies:
    """A model that says exactly what the test tells it to."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def complete(self, system, messages):
        self.seen.append((system, [dict(m) for m in messages]))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, str) else json.dumps(reply)


def say(text, action="continue", slot_id=None):
    return {"say": text, "action": action, "slot_id": slot_id}


def test_a_normal_call_books_an_offered_slot():
    llm = Replies(
        say("Thank you. Would Monday at 10 in the morning suit you?"),
        say("You're booked for Monday at 10.", "book", "mon10"),
    )
    call = voice.VoiceAgent(llm, CONTEXT)
    assert "City Health Centre" in call.greeting() and "Asha" in call.greeting()
    assert call.reply("Yes, speaking").action == "continue"
    turn = call.reply("Monday is fine")
    assert turn.action == "book" and turn.slot.id == "mon10"
    assert call.outcome.result == "booked" and call.outcome.slot.label.startswith("Monday")
    # The model is given the call details once, and the instructions never change (so they cache).
    system, messages = llm.seen[-1]
    assert system == voice.SYSTEM and "Available slots: mon10 = Monday" in messages[0]["content"]


@pytest.mark.parametrize(
    "leak",
    [
        "It is about your TB test.",
        "Your chest X-ray needs a follow-up.",
        "The result was positive.",
        "आपकी टीबी की जाँच के लिए।",
        "We need a sputum sample.",
    ],
)
def test_a_reply_that_reveals_health_information_is_never_spoken(leak):
    call = voice.VoiceAgent(Replies(say(leak)), CONTEXT)
    turn = call.reply("What is this about?")
    assert voice.is_safe(turn.say) and "clinic staff will explain" in turn.say
    assert turn.action == "continue" and call.blocked == 1
    # The unsafe sentence is not kept in the conversation either.
    assert leak not in json.dumps(call.history, ensure_ascii=False)


def test_the_instructions_and_fixed_lines_are_themselves_safe_to_speak():
    for line in (voice.FALLBACK, voice.GOODBYE, voice.VoiceAgent(Replies(), CONTEXT).greeting()):
        assert voice.is_safe(line), line


def test_booking_a_slot_that_was_not_offered_is_refused():
    call = voice.VoiceAgent(Replies(say("Booked for Sunday at midnight.", "book", "sun0")), CONTEXT)
    turn = call.reply("Sunday midnight")
    assert turn.action == "continue" and turn.slot is None and call.outcome.result == "no_answer"


def test_model_failures_do_not_end_the_call_abruptly():
    call = voice.VoiceAgent(
        Replies(RuntimeError("timeout"), "not json", say("", "continue"), say("Hi", "dance")), CONTEXT
    )
    for _ in range(4):
        turn = call.reply("hello?")
        assert (turn.say, turn.action) == (voice.FALLBACK, "continue")


def test_opt_out_wrong_person_and_callback_are_recorded():
    for action in ("opt_out", "wrong_person", "callback"):
        call = voice.VoiceAgent(Replies(say("Understood. Goodbye.", action)), CONTEXT)
        assert call.reply("...").action == action and call.outcome.result == action


def test_a_call_that_goes_on_too_long_ends_politely():
    call = voice.VoiceAgent(Replies(*[say("Could you say that again?")] * 40), CONTEXT)
    turns = [call.reply("mmm") for _ in range(voice.MAX_TURNS + 2)]
    assert turns[-1].action == "end" and "0191 555 0100" in turns[-1].say and call.outcome.result == "callback"


def test_twilio_signature_check():
    url, params, token = "https://example.org/twiml?call=abc", {"CallSid": "CA1", "From": "+15550001"}, "secret"
    payload = url + "CallSidCA1From+15550001"
    good = base64.b64encode(hmac.new(token.encode(), payload.encode(), hashlib.sha1).digest()).decode()
    assert server.twilio_signature_ok(url, params, good, token)
    assert not server.twilio_signature_ok(url, {**params, "From": "+15550002"}, good, token)
    assert not server.twilio_signature_ok(url, params, good, "other")


@pytest.fixture
def relay(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "BOOKINGS", tmp_path / "bookings.jsonl")
    monkeypatch.setenv("PUBLIC_URL", "https://voice.example.org")
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    server.pending.clear()
    server.app.state.make_llm = ScriptedLLM
    with TestClient(server.app) as client:
        yield client, tmp_path / "bookings.jsonl"


BODY = {
    "case_id": 23,
    "first_name": "Asha",
    "clinic": "City Health Centre",
    "place": "Room 4",
    "clinic_phone": "0191 555 0100",
    "slots": [{"id": "mon10", "label": "Monday at 10 in the morning"}],
}


def test_relay_runs_a_whole_call_and_records_only_the_case_and_slot(relay):
    client, bookings = relay
    token = client.post("/calls", json=BODY).json()["token"]
    twiml = client.post(f"/twiml?call={token}")
    assert twiml.status_code == 200 and 'url="wss://voice.example.org/ws?call=' in twiml.text
    assert "Am I speaking with Asha?" in twiml.text and 'language="en-IN"' in twiml.text

    with client.websocket_connect(f"/ws?call={token}") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA1"}))
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "Yes, this is Asha", "last": True}))
        offer = json.loads(ws.receive_text())
        assert offer["type"] == "text" and "Monday at 10" in offer["token"] and offer["last"] is True
        ws.send_text(json.dumps({"type": "interrupt"}))  # ignored
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "Yes please", "last": True}))
        assert "booked" in json.loads(ws.receive_text())["token"]

    (entry,) = [json.loads(line) for line in bookings.read_text(encoding="utf-8").splitlines()]
    assert entry["case_id"] == 23 and entry["result"] == "booked" and entry["slot"]["id"] == "mon10"
    assert "Asha" not in json.dumps(entry) and "phone" not in json.dumps(entry)  # no name or number is stored
    # The token worked once only.
    with pytest.raises(Exception), client.websocket_connect(f"/ws?call={token}") as ws:  # noqa: B017
        ws.receive_text()


def test_relay_refuses_unknown_calls_unsafe_names_and_forged_twilio_requests(relay, monkeypatch):
    client, _ = relay
    assert client.post("/twiml?call=nope").status_code == 404
    bad = client.post("/calls", json={**BODY, "clinic": "District TB Centre"})
    assert bad.status_code == 422 and "neutral name" in bad.json()["error"]
    token = client.post("/calls", json=BODY).json()["token"]
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    assert (
        client.post(
            f"/twiml?call={token}", data={"CallSid": "CA1"}, headers={"X-Twilio-Signature": "forged"}
        ).status_code
        == 403
    )
