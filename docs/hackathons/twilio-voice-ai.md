# Twilio Voice AI: the call that books a follow-up and gives nothing away

**Status:** conversation rules, safety filter and Twilio relay tested end to end with a scripted model; no real call made yet.

## Submission text

**Name:** Followthrough Voice

**Tagline:** A voice agent that books a medical follow-up without ever saying what it is for.

**Inspiration**
In one TB programme in Bihar, 56% of people flagged never got the next test. Text reminders are easy to miss. A phone call gets an answer, but anyone can pick up a phone or overhear it, and stigma is a documented reason people drop out. We wanted a call that is useful and completely discreet.

**What it does**
The agent phones a person who has agreed to be called, confirms it is speaking to them, offers appointment slots and books one. It never names or hints at the disease, the test, a body part or a result, however it is asked. If someone else answers, it says nothing about why it called. It handles "who is this?" honestly (an automated assistant for the clinic), offers a call back, and records opt-outs. English and Hindi.

**How we built it**
- **Twilio ConversationRelay** handles speech in both directions; our server exchanges text over a WebSocket.
- **Claude** holds the conversation. Each turn is a structured output: what to say plus an action (continue, book, callback, opt out, wrong person, end), so the server never parses free text.
- **Two layers of safety.** The model is instructed that it does not know why the visit is needed. Then every sentence is checked against a list of revealing terms in English and Hindi before it is spoken; if the model slips, the caller hears a safe line instead and the unsafe text is discarded.
- **Hard rules in code, not prompts:** a booking is accepted only for a slot that was actually offered; a clinic name that would reveal the purpose is refused when the call is set up; Twilio's request signature is verified; call tokens work once.
- The call record is a case number, the outcome and the slot. No name, no number, no transcript.

**Challenges**
Making discretion something we can test, not just hope for. The filter and the rules are plain code with tests that feed the agent leaking sentences and check the caller never hears them.

**Accomplishments**
A voice agent whose most important property, never revealing health information, is enforced outside the model.

**What we learned**
For sensitive calls, the model should be the conversationalist and code should be the guard.

**What's next**
Write bookings back into the Followthrough case; tune latency for live calls; test Hindi speech quality; a pilot with a screening programme, with consent recorded per person.

**Built with:** Twilio ConversationRelay, Twilio Voice, Claude (Anthropic API), Python, Starlette

**What changed during the hackathon period** (Twilio asks for this when work predates it): the Followthrough workflow was started on 10 December 2026; the voice agent in `integrations/voice-agent` was written from scratch on 11 December 2026 and is the whole submission. The git history shows it.

**Links:** repository https://github.com/Dupahar/followthrough · code `integrations/voice-agent`

## Demo video script (under 3 minutes, a live call in the first 15 seconds)

| Time | Show | Say |
|---|---|---|
| 0:00 | A phone ringing; answer on speaker | (Live) "Hello, this is an automated call from City Health Centre. Am I speaking with Asha?" |
| 0:15 | The call continues: confirm identity, slot offered | Let the call speak for itself. |
| 0:35 | Ask: "What is this about? Is something wrong?" | Agent: the clinic asked it to arrange a routine follow-up; staff will explain. |
| 0:55 | Accept a slot; agent confirms; hang up. Show `bookings.jsonl`: case, slot, no name | The record: a case number and a slot. Nothing else. |
| 1:15 | Second call: a "family member" answers | It says nothing about why it called and offers to call back. |
| 1:40 | Code: the filter test with leaking sentences | Discretion is enforced in code: these sentences can never be spoken. |
| 2:10 | The 56% animation | Why it matters: more than half of flagged people never got the next test. |
| 2:40 | Banner | Followthrough Voice. |

## What only you can do

- [ ] Read the Twilio hackathon rules while signed in (it reportedly accepts work significantly updated since 1 Dec with an explanation, and requires a Twilio account).
- [ ] Twilio account; verify each team member's number; a non-Indian Twilio number for calls to India. Upgrade from trial before judging so judges can be called.
- [ ] Model credentials: `ant auth login` or `ANTHROPIC_API_KEY`.
- [ ] Run a real call (steps in `integrations/voice-agent/README.md`) and fix what it turns up. Consider a faster model through `VOICE_AGENT_MODEL` if the pause before replies is long.
- [ ] Record the video with a live call; submit on Devpost.
