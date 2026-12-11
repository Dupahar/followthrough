"""Try the booking call in a terminal: you type what the person says.

    python simulate.py            # scripted stand-in model, no account needed
    python simulate.py --claude   # the real model (ant auth login, or ANTHROPIC_API_KEY)
    python simulate.py --say "yes" --say "what is this about?" --say "ok monday"

Prints each line the agent would speak, the action it took, and the record
that would be kept. Nothing is dialled.
"""

from __future__ import annotations

import argparse

from agent import CallContext, Slot, VoiceAgent
from fake_llm import ScriptedLLM

CONTEXT = CallContext(
    case_id=23,
    first_name="Asha",
    clinic="City Health Centre",
    place="Room 4",
    clinic_phone="0191 555 0100",
    slots=(Slot("mon10", "Monday at 10 in the morning"), Slot("tue4", "Tuesday at 4 in the afternoon")),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--claude", action="store_true", help="use the real model instead of the scripted one")
    parser.add_argument("--say", action="append", help="scripted lines for the person, instead of typing")
    args = parser.parse_args()
    if args.claude:
        from llm import ClaudeLLM

        llm = ClaudeLLM()
    else:
        llm = ScriptedLLM()
    call = VoiceAgent(llm, CONTEXT)
    print(f"Agent:  {call.greeting()}")
    lines = iter(args.say) if args.say else None
    while True:
        try:
            heard = next(lines) if lines else input("Person: ")
        except (StopIteration, EOFError):
            break
        if lines:
            print(f"Person: {heard}")
        turn = call.reply(heard)
        print(f"Agent:  {turn.say}   [{turn.action}]")
        if turn.action in ("end", "opt_out", "wrong_person", "book", "callback"):
            break
    slot = call.outcome.slot.label if call.outcome.slot else "none"
    print(
        f"\nRecord kept: case {CONTEXT.case_id}, result {call.outcome.result}, slot {slot}, replies blocked {call.blocked}"
    )


if __name__ == "__main__":
    main()
