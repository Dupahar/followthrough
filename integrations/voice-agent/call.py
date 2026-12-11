"""Place one booking call through Twilio.

    python call.py --to +1XXXXXXXXXX --case 23 --name Asha --clinic "City Health Centre" \
        --place "Room 4" --clinic-phone "0191 555 0100" \
        --slot mon10="Monday at 10 in the morning" --slot tue4="Tuesday at 4 in the afternoon"

Needs the server running (uvicorn server:app --port 8080) and:
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM (your Twilio number), PUBLIC_URL

Only call people who have agreed to be called. On a Twilio trial account the
number must be verified first, and calls to Indian numbers must come from a
non-Indian Twilio number (TRAI rules).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import urllib.parse
import urllib.request


def post_json(url: str, body: dict) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--to", required=True, help="number to call, in +country format; must have consented")
    parser.add_argument("--case", type=int, required=True)
    parser.add_argument("--name", required=True, help="first name only")
    parser.add_argument("--clinic", required=True)
    parser.add_argument("--place", required=True)
    parser.add_argument("--clinic-phone", required=True)
    parser.add_argument("--slot", action="append", required=True, metavar='ID="spoken label"')
    parser.add_argument("--language", default="English", choices=["English", "Hindi"])
    parser.add_argument("--server", default="http://127.0.0.1:8080")
    args = parser.parse_args()

    slots = [{"id": s.split("=", 1)[0], "label": s.split("=", 1)[1]} for s in args.slot]
    token = post_json(
        f"{args.server}/calls",
        {
            "case_id": args.case,
            "first_name": args.name,
            "clinic": args.clinic,
            "place": args.place,
            "clinic_phone": args.clinic_phone,
            "slots": slots,
            "language": args.language,
        },
    )["token"]

    sid, auth = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
    public = os.environ["PUBLIC_URL"].rstrip("/")
    form = urllib.parse.urlencode(
        {"To": args.to, "From": os.environ["TWILIO_FROM"], "Url": f"{public}/twiml?call={token}"}
    )
    request = urllib.request.Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json",
        data=form.encode(),
        headers={"Authorization": "Basic " + base64.b64encode(f"{sid}:{auth}".encode()).decode()},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        call = json.loads(response.read())
    print(f"calling: {call.get('sid')} ({call.get('status')}); the outcome will be appended to bookings.jsonl")


if __name__ == "__main__":
    main()
