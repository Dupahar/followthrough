"""Twilio ConversationRelay server for the booking call.

    uvicorn server:app --port 8080          (run from integrations/voice-agent)

Twilio fetches /twiml when the call connects, then opens a WebSocket to /ws
and sends what the person says as text; this server replies with text for
Twilio to speak. Speech recognition and the voice are Twilio's.

Environment:
    PUBLIC_URL            https address Twilio can reach (a tunnel in development)
    TWILIO_AUTH_TOKEN     to verify that /twiml requests really come from Twilio
    VOICE_AGENT_FAKE=1    use a scripted model instead of Claude (for a dry run)

Bookings are appended to bookings.jsonl: the case number, the outcome and the
chosen slot. No name, no phone number.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr

from agent import LLM, CallContext, Slot, VoiceAgent, is_safe
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

BOOKINGS = Path(os.environ.get("VOICE_AGENT_BOOKINGS", "bookings.jsonl"))
CALL_TTL_SECONDS = 15 * 60
LANGUAGE_CODES = {"English": "en-IN", "Hindi": "hi-IN"}

# Calls waiting to connect: a random one-time token -> the call's context.
pending: dict[str, tuple[float, CallContext]] = {}


def make_llm() -> LLM:
    if os.environ.get("VOICE_AGENT_FAKE") == "1":
        from fake_llm import ScriptedLLM

        return ScriptedLLM()
    from llm import ClaudeLLM

    return ClaudeLLM()


def register_call(context: CallContext) -> str:
    """Remember a call about to be placed; returns the token for its TwiML URL."""
    for text in (context.clinic, context.place, context.first_name, *(s.label for s in context.slots)):
        if not is_safe(text):
            raise ValueError(f"{text!r} would reveal health information on the call; use a neutral name")
    if not context.slots:
        raise ValueError("at least one slot is needed")
    now = time.time()
    for token in [t for t, (made, _) in pending.items() if now - made > CALL_TTL_SECONDS]:
        del pending[token]
    token = secrets.token_urlsafe(24)
    pending[token] = (now, context)
    return token


def twilio_signature_ok(url: str, params: dict[str, str], signature: str, auth_token: str) -> bool:
    """Twilio signs the full URL plus the sorted POST fields with the account's auth token."""
    payload = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    expected = base64.b64encode(hmac.new(auth_token.encode(), payload.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(expected, signature)


def record(context: CallContext, agent: VoiceAgent) -> dict[str, Any]:
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "case_id": context.case_id,
        "result": agent.outcome.result,
        "slot": asdict(agent.outcome.slot) if agent.outcome.slot else None,
        "blocked_replies": agent.blocked,
    }
    with BOOKINGS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


async def create_call(request: Request) -> Response:
    """Local use only (call.py): register a call's details before dialling."""
    if request.client is None or request.client.host not in ("127.0.0.1", "::1", "testclient"):
        return JSONResponse({"error": "local requests only"}, status_code=403)
    body = await request.json()
    try:
        context = CallContext(
            case_id=int(body["case_id"]),
            first_name=str(body["first_name"]),
            clinic=str(body["clinic"]),
            place=str(body["place"]),
            clinic_phone=str(body["clinic_phone"]),
            slots=tuple(Slot(str(s["id"]), str(s["label"])) for s in body["slots"]),
            language=body.get("language", "English"),
        )
        token = register_call(context)
    except (KeyError, TypeError, ValueError) as exc:
        return JSONResponse({"error": str(exc)}, status_code=422)
    return JSONResponse({"token": token})


async def twiml(request: Request) -> Response:
    token = request.query_params.get("call", "")
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
    public = os.environ.get("PUBLIC_URL", "").rstrip("/")
    if auth_token:
        form = {k: str(v) for k, v in (await request.form()).items()}
        url = f"{public}{request.url.path}?{request.url.query}"
        if not twilio_signature_ok(url, form, request.headers.get("x-twilio-signature", ""), auth_token):
            return Response("forbidden", status_code=403)
    if token not in pending:
        return Response("unknown call", status_code=404)
    context = pending[token][1]
    greeting = VoiceAgent(llm=None, context=context).greeting()  # type: ignore[arg-type]
    ws_url = public.replace("https://", "wss://", 1) + f"/ws?call={token}"
    language = LANGUAGE_CODES.get(context.language, "en-IN")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
        f"<ConversationRelay url={quoteattr(ws_url)} welcomeGreeting={quoteattr(greeting)} language={quoteattr(language)} />"
        "</Connect></Response>"
    )
    return Response(xml, media_type="text/xml")


async def relay(websocket: WebSocket) -> None:
    token = websocket.query_params.get("call", "")
    entry = pending.pop(token, None)  # one use: a token cannot be replayed
    if entry is None:
        await websocket.close(code=4404)
        return
    context = entry[1]
    await websocket.accept()
    agent = VoiceAgent(llm=websocket.app.state.make_llm(), context=context)
    try:
        while True:
            message = json.loads(await websocket.receive_text())
            if message.get("type") != "prompt":
                continue  # setup, interrupt, dtmf and errors need no reply here
            turn = agent.reply(str(message.get("voicePrompt", "")))
            await websocket.send_text(json.dumps({"type": "text", "token": turn.say, "last": True}))
            if turn.action in ("end", "opt_out", "wrong_person"):
                await websocket.send_text(json.dumps({"type": "end"}))
                break
    except WebSocketDisconnect:
        pass
    finally:
        record(context, agent)


app = Starlette(
    routes=[
        Route("/calls", create_call, methods=["POST"]),
        Route("/twiml", twiml, methods=["POST"]),
        WebSocketRoute("/ws", relay),
    ]
)
app.state.make_llm = make_llm
