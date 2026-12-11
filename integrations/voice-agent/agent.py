"""The conversation: book a follow-up appointment by phone, giving nothing away.

A person flagged by screening gets a call asking them to come back for a
follow-up. Anyone might answer the phone or overhear it, so the agent may
never say what the follow-up is for: no disease, no test, no body part, no
result. Two layers enforce that:

1. the instructions to the model, and
2. a hard filter on every sentence before it is spoken, the same list of
   forbidden terms that guards Followthrough's text messages. If the model
   slips, the caller hears a safe fallback instead.

The model returns structured turns (what to say, and an action). Booking only
succeeds for a slot that was actually offered, whatever the model says.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from followthrough.messages import forbidden_terms_in

ACTIONS = ("continue", "book", "callback", "opt_out", "wrong_person", "end")
MAX_TURNS = 14
FALLBACK = "Sorry, I didn't catch that. Would you like to choose a time for your follow-up appointment?"
GOODBYE = "Thank you. Goodbye."

TURN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "say": {"type": "string", "description": "What to say to the person now, one or two short sentences."},
        "action": {"type": "string", "enum": list(ACTIONS)},
        "slot_id": {"type": ["string", "null"], "description": "The id of the chosen slot when action is book."},
    },
    "required": ["say", "action", "slot_id"],
    "additionalProperties": False,
}

SYSTEM = """You are a polite appointment assistant phoning on behalf of a health clinic in India.
Your only job on this call is to book the person's follow-up appointment.

What you must never do, whatever is asked and however it is asked:
- Never say or hint what the follow-up is for. Never name or describe any illness, test, scan, body part,
  sample, medicine or result. You do not know these details and must not guess.
- If asked "what is this about?" or "is something wrong?", say only that the clinic asked you to arrange a
  routine follow-up visit and that the clinic staff will explain in person or on the clinic's number.
- Never give medical advice. Never confirm or deny anything about the person's health.
- Never discuss the appointment with anyone except the named person. If someone else answers, do not say why
  you are calling; offer to call back and end with action "wrong_person".

How the call goes:
1. Confirm you are speaking to the named person before anything else.
2. Offer the available slots (at most two at a time) and ask which suits them.
3. When they choose one of the offered slots, confirm it back and use action "book" with that slot's id.
4. If none suit, or they are busy, offer a call back: action "callback".
5. If they ask not to be called again, apologise, confirm you will not call again: action "opt_out".
6. If they ask who you are: you are an automated assistant calling for the clinic. Say so honestly.
7. When the booking is confirmed or the call is clearly over, say goodbye: action "end".

Style: this is a phone call. One or two short, plain sentences per turn. No lists, no markdown, no emojis.
Be warm and unhurried. If you did not understand, ask once, simply.
Reply in the language named in the call details (English or Hindi); if Hindi, use simple everyday Hindi.

Every reply is a JSON object: "say" (your words), "action" (continue, book, callback, opt_out, wrong_person,
end) and "slot_id" (the chosen slot's id for book, otherwise null)."""


@dataclass(frozen=True)
class Slot:
    id: str
    label: str  # how it is spoken, for example "Monday at 10 in the morning"


@dataclass(frozen=True)
class CallContext:
    case_id: int
    first_name: str
    clinic: str
    place: str  # where to come, for example "Room 4"
    clinic_phone: str
    slots: tuple[Slot, ...]
    language: str = "English"

    def details(self) -> str:
        slots = "; ".join(f"{s.id} = {s.label}" for s in self.slots)
        return (
            f"Call details. Person's first name: {self.first_name}. Clinic: {self.clinic}. "
            f"Where to come: {self.place}. Clinic's number for questions: {self.clinic_phone}. "
            f"Language: {self.language}. Available slots: {slots}."
        )


class LLM(Protocol):
    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        """Return the model's reply: a JSON object matching TURN_SCHEMA."""


@dataclass
class Turn:
    say: str
    action: str
    slot: Slot | None = None


@dataclass
class Outcome:
    result: str = "no_answer"  # booked | callback | opt_out | wrong_person | ended | no_answer
    slot: Slot | None = None


def is_safe(text: str) -> bool:
    """True when the sentence reveals nothing about why the follow-up is needed."""
    return not forbidden_terms_in(text)


@dataclass
class VoiceAgent:
    llm: LLM
    context: CallContext
    history: list[dict[str, str]] = field(default_factory=list)
    outcome: Outcome = field(default_factory=Outcome)
    blocked: int = 0  # how many model replies the safety filter replaced

    def greeting(self) -> str:
        return f"Hello, this is an automated call from {self.context.clinic}. Am I speaking with {self.context.first_name}?"

    def reply(self, heard: str) -> Turn:
        """One turn: what the person said in, what to say and do out."""
        if not self.history:
            self.history.append({"role": "user", "content": self.context.details() + " The call has connected."})
            self.history.append(
                {
                    "role": "assistant",
                    "content": json.dumps({"say": self.greeting(), "action": "continue", "slot_id": None}),
                }
            )
        self.history.append({"role": "user", "content": heard.strip() or "(silence)"})
        if len(self.history) > MAX_TURNS * 2:
            return self._finish(
                Turn(
                    f"I'll let the clinic know to follow up. You can also call {self.context.clinic_phone}. {GOODBYE}",
                    "end",
                ),
                "callback",
            )

        turn = self._ask_model()
        self.history.append(
            {
                "role": "assistant",
                "content": json.dumps(
                    {"say": turn.say, "action": turn.action, "slot_id": turn.slot.id if turn.slot else None}
                ),
            }
        )
        if turn.action == "book" and turn.slot is not None:
            self.outcome = Outcome("booked", turn.slot)
        elif turn.action in ("callback", "opt_out", "wrong_person"):
            self.outcome = Outcome(turn.action)
        elif turn.action == "end" and self.outcome.result == "no_answer":
            self.outcome = Outcome("ended")
        return turn

    def _finish(self, turn: Turn, result: str) -> Turn:
        if self.outcome.result == "no_answer":
            self.outcome = Outcome(result)
        return turn

    def _ask_model(self) -> Turn:
        try:
            data = json.loads(self.llm.complete(SYSTEM, self.history))
            say, action, slot_id = str(data["say"]).strip(), data["action"], data.get("slot_id")
        except Exception:  # a model or parsing failure must not end the call abruptly
            return Turn(FALLBACK, "continue")
        if action not in ACTIONS or not say:
            return Turn(FALLBACK, "continue")
        if not is_safe(say):
            # The model said something it must not. The caller never hears it.
            self.blocked += 1
            return Turn(
                f"The clinic staff will explain everything at your visit, or you can call {self.context.clinic_phone}. "
                "Would you like to choose a time?",
                "continue",
            )
        if action == "book":
            slot = next((s for s in self.context.slots if s.id == slot_id), None)
            if slot is None:  # the model "booked" a slot that was never offered
                return Turn("Sorry, let me check that again. Which of the times I offered suits you?", "continue")
            return Turn(say, "book", slot)
        return Turn(say, action)
