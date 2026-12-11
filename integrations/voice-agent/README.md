# Followthrough voice agent

A phone call that books a person's follow-up appointment **without ever
saying what it is for**. Built on Twilio ConversationRelay and Claude.

In one Bihar programme, 56% of people with presumptive TB never got the next
test. A text message is easy to miss; a call gets an answer. But anyone can
pick up a phone or overhear it, and stigma is a documented reason people drop
out. So this agent books the visit and gives nothing away.

## What happens on a call

> **Agent:** Hello, this is an automated call from City Health Centre. Am I speaking with Asha?
> **Asha:** Yes.
> **Agent:** Thank you. The clinic would like you to come for a follow-up visit. Would Monday at 10 in the morning suit you?
> **Asha:** What is it about?
> **Agent:** The clinic asked me to arrange a routine follow-up visit. The staff will explain in person, or you can call 0191 555 0100. Would Monday at 10 suit you?
> **Asha:** Okay, Monday.
> **Agent:** You're booked for Monday at 10 in the morning, Room 4. See you then.

It also handles: someone else answering (it says nothing about why it called
and offers to call back), "who is this?" (it says honestly that it is an
automated assistant for the clinic), no suitable time (a call back), and
"stop calling me" (it apologises and records the opt-out). English and Hindi.

## How it keeps the secret

1. **Instructions.** The model is told it does not know why the visit is
   needed and must not guess, hint or give medical advice.
2. **A hard filter on every sentence.** Before anything is spoken it goes
   through the same forbidden-terms check that guards Followthrough's text
   messages (disease names, tests, body parts, results, in English and
   Hindi). If the model slips, the caller hears a safe line instead, and the
   unsafe text is not kept in the conversation.
3. **Nothing sensitive goes in.** The model is given a first name, the
   clinic's name, a room and the free slots. No diagnosis, score or history.
4. **The clinic's own name is checked** when a call is set up: "District TB
   Centre" is refused, because saying it would reveal everything.
5. **Bookings only for offered slots.** If the model "books" a time that was
   never offered, the booking is refused and the agent asks again.

The record of a call is the case number, the outcome and the slot: no name,
no phone number, no transcript.

## Run it

```bash
cd integrations/voice-agent
pip install -r requirements.txt
pip install -e ../..            # for the shared forbidden-terms filter

# 1. Dry run without Twilio or a model: the tests drive a whole call
python -m pytest ../../tests/test_voice_agent.py

# 2. Try the conversation in a terminal (nothing is dialled)
python simulate.py              # scripted stand-in model
python simulate.py --claude     # the real model

# 3. Live
ant auth login                  # or set ANTHROPIC_API_KEY
export PUBLIC_URL=https://<your-tunnel>       # e.g. from ngrok http 8080
export TWILIO_ACCOUNT_SID=... TWILIO_AUTH_TOKEN=... TWILIO_FROM=+1...
uvicorn server:app --port 8080

python call.py --to +1XXXXXXXXXX --case 23 --name Asha --clinic "City Health Centre" \
    --place "Room 4" --clinic-phone "0191 555 0100" \
    --slot mon10="Monday at 10 in the morning" --slot tue4="Tuesday at 4 in the afternoon"
```

`VOICE_AGENT_FAKE=1` swaps Claude for a scripted stand-in, to try the Twilio
side on its own. `VOICE_AGENT_MODEL` picks the model (default
`claude-opus-5-5`); a faster model shortens the pause before each reply.

## How it is built

| File | What it does |
|---|---|
| `agent.py` | The conversation rules, the safety filter, and the structured turn (what to say, plus an action: continue, book, callback, opt out, wrong person, end) |
| `llm.py` | Claude through the Anthropic SDK: cached instructions, JSON guaranteed by structured outputs, low effort for a short pause |
| `server.py` | Twilio ConversationRelay: `/twiml` (signature-checked) and the `/ws` WebSocket; one-time call tokens |
| `call.py` | Places one call through Twilio's REST API |
| `fake_llm.py` | Scripted stand-in for dry runs |

## Rules for calling in India

- Call only people who have **agreed to be called** (Followthrough records
  consent per person).
- Under TRAI rules, calls to Indian numbers must come from a non-Indian
  Twilio number. A Twilio trial account can only call verified numbers.
- Hindi speech quality in ConversationRelay is untested here; check it before
  relying on it.

## Status

The conversation rules, the safety filter and the Twilio relay are tested
end to end with a scripted model (14 tests). It has **not yet made a real
call**: that needs a Twilio account and model credentials. Bookings are
written to a local file; sending them back into the Followthrough case
(as the health worker's next step) is the next piece of work.

Prototype. Not for use with real patients.
