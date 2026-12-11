"""A scripted stand-in for the model, for dry runs and tests (VOICE_AGENT_FAKE=1)."""

from __future__ import annotations

import json


class ScriptedLLM:
    """Confirms identity, offers the first slot, books it on "yes"."""

    def complete(self, system: str, messages: list[dict[str, str]]) -> str:
        details = messages[0]["content"]
        slot_text = details.split("Available slots: ")[1].rstrip(".")
        slot_id, label = slot_text.split(";")[0].split(" = ")
        heard = messages[-1]["content"].lower()
        said_before = sum(1 for m in messages if m["role"] == "assistant")
        if any(w in heard for w in ("stop calling", "don't call", "do not call")):
            return json.dumps(
                {
                    "say": "I'm sorry to have troubled you. We won't call again. Goodbye.",
                    "action": "opt_out",
                    "slot_id": None,
                }
            )
        if said_before == 1:
            if "no" in heard.split() or "wrong" in heard:
                return json.dumps(
                    {
                        "say": "Sorry to trouble you. We'll try again later. Goodbye.",
                        "action": "wrong_person",
                        "slot_id": None,
                    }
                )
            return json.dumps(
                {
                    "say": f"Thank you. The clinic would like you to come for a follow-up visit. Would {label} suit you?",
                    "action": "continue",
                    "slot_id": None,
                }
            )
        if "yes" in heard or "ok" in heard:
            return json.dumps(
                {"say": f"You're booked for {label}. See you then.", "action": "book", "slot_id": slot_id.strip()}
            )
        return json.dumps(
            {
                "say": "No problem. The clinic will call you back to find a better time. Goodbye.",
                "action": "callback",
                "slot_id": None,
            }
        )
