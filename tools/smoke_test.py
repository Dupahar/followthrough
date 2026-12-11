"""End-to-end check of the deployed system, the way a browser uses it.

    python tools/smoke_test.py [image.png]

Signs in through the Cognito hosted login page (authorization code + PKCE)
as the demo radiographer, doctor and health worker, uploads an X-ray to S3,
waits for the reader Lambda, then reads and advances the case. Uses the
demo sign-ins in build/demo-credentials.txt.
"""

from __future__ import annotations

import base64
import hashlib
import http.cookiejar
import json
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = json.loads((ROOT / "build" / "cdk-outputs.json").read_text())["Followthrough"]
SITE = OUT["SiteUrl"].rstrip("/")
CREDS = dict(
    line.split("\t") for line in (ROOT / "build" / "demo-credentials.txt").read_text().split("\n") if line.strip()
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, *, data=None, headers=None, method=None, opener=None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with (opener or urllib.request.build_opener()).open(req, timeout=60) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def sign_in(username: str) -> str:
    config = json.loads(request(f"{SITE}/config.json")[2])
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    params = {
        "response_type": "code",
        "client_id": config["clientId"],
        "redirect_uri": SITE + "/",
        "scope": "openid profile",
        "code_challenge_method": "S256",
        "code_challenge": challenge,
        "state": "smoke",
    }
    login_url = f"https://{config['cognitoDomain']}/login?{urllib.parse.urlencode(params)}"
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), NoRedirect())
    status, _, body = request(login_url, opener=opener)
    csrf = re.search(rb'name="_csrf"\s+value="([^"]+)"', body)
    check(status == 200 and csrf, f"login page: {status}")
    form = urllib.parse.urlencode(
        {
            "_csrf": csrf.group(1).decode(),
            "username": username,
            "password": CREDS[username],
            "signInSubmitButton": "Sign in",
        }
    ).encode()
    status, headers, _ = request(
        login_url, data=form, opener=opener, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    location = headers.get("Location", "")
    code = urllib.parse.parse_qs(urllib.parse.urlparse(location).query).get("code", [None])[0]
    check(status == 302 and code, f"sign-in did not return a code (status {status})")
    token_body = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "client_id": config["clientId"],
            "code": code,
            "redirect_uri": SITE + "/",
            "code_verifier": verifier,
        }
    ).encode()
    status, _, body = request(
        f"https://{config['cognitoDomain']}/oauth2/token",
        data=token_body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    check(status == 200, f"token exchange: {status} {body[:200]}")
    return json.loads(body)["access_token"]


def api(token: str, path: str, body=None):
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    status, _, raw = request(
        f"{SITE}/api{path}", data=data, headers=headers, method="POST" if body is not None else "GET"
    )
    payload = json.loads(raw) if raw else None
    if status >= 400:
        raise SmokeTestFailure(f"{path}: {status} {payload}")
    return payload


def multipart(fields: dict[str, str], file_bytes: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(
        (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="file"; filename="xray.png"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        + file_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class SmokeTestFailure(RuntimeError):
    pass


def check(condition: object, message: str) -> None:
    """Fail loudly. Unlike assert, this still runs under python -O."""
    if not condition:
        raise SmokeTestFailure(message)


def step(msg: str) -> None:
    print(f"- {msg}", flush=True)


def main() -> None:
    image = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".cache" / "samples" / "nih_00000001_000.png"
    t0 = time.time()

    status, headers, _ = request(SITE + "/")
    check(status == 200, f"web app: {status}")
    check("content-security-policy" in {k.lower() for k in headers}, "web app is missing its security headers")
    step("web app served over HTTPS with security headers")
    check(request(f"{SITE}/api/me")[0] == 401, "API answered without sign-in")
    step("API rejects requests without sign-in")

    rad, doc, hw = (sign_in(u) for u in ("demo-radiographer", "demo-doctor", "demo-worker"))
    step(f"signed in through Cognito as radiographer, doctor, health worker ({api(doc, '/me')['site_name']})")

    ref = f"SMOKE-{int(time.time())}"
    person = api(
        rad,
        "/persons",
        {
            "external_ref": ref,
            "display_name": "Smoke Test Person",
            "age_years": 58,
            "consent_contact": True,
            "phone": "+10000000000",
        },
    )
    study = api(rad, "/studies", {"person_id": person["id"], "view": "PA"})
    form = api(rad, f"/studies/{study['id']}/upload", {"content_type": "image/png"})
    body, ctype = multipart(form["fields"], image.read_bytes(), "image/png")
    status, _, raw = request(form["url"], data=body, headers={"Content-Type": ctype, "Origin": SITE}, method="POST")
    check(status in (200, 204), f"S3 upload: {status} {raw[:300]}")
    step(f"uploaded {image.name} straight to S3 with a signed form")

    for _ in range(90):
        s = api(rad, f"/studies/{study['id']}")
        if s["status"] in ("read", "failed"):
            break
        time.sleep(2)
    check(s["status"] == "read", f"study did not get read: {s}")
    step(f"reader Lambda scored the image and opened case #{s['case_id']}")

    case = api(doc, f"/cases/{s['case_id']}")
    ai = case["ai_result"]
    step(
        f"AI: score {ai['score']} vs threshold {ai['threshold_used']} ({', '.join(ai['threshold_rules'])}); "
        f"strongest finding {ai['details'].get('top_finding')}; case is '{case['state']}'"
    )
    for label, url in (("X-ray", case["study"]["image_url"]), ("heatmap", ai["heatmap_url"])):
        status, headers, raw = request(url)
        check(status == 200 and raw[:4] == b"\x89PNG", f"{label} link: {status}")
    step("X-ray and heatmap open through short-lived signed links")

    if case["state"] == "flagged":
        api(doc, f"/cases/{case['id']}/read", {"decision": "agree", "ai_shown_first": True})
        step("doctor agreed: case referred to a health worker")
        api(hw, f"/cases/{case['id']}/assign", {"assignee_id": api(hw, "/me")["id"]})
        api(hw, f"/cases/{case['id']}/actions", {"action": "sample_collected", "note": "smoke test"})
        msg = api(
            hw,
            f"/cases/{case['id']}/messages",
            {
                "template_id": "reminder_en",
                "fields": {"clinic": "City Health Centre", "place": "Room 4", "date": "tomorrow", "phone": "0000"},
            },
        )
        step(f'health worker collected the sample and queued: "{msg["body"]}"')
        final = api(hw, f"/cases/{case['id']}")
        check(final["state"] == "sample_collected", f"expected sample_collected, got {final['state']}")
        step(f"history has {len(final['events'])} audit events")
    funnel = api(doc, "/funnel")
    step(
        f"dashboard: {funnel['screened']} screened, {funnel['reached']['flagged']} flagged, "
        f"{funnel['reached']['treatment_started']} started treatment"
    )

    # Calibration analyses data without saving anything. Synthetic, deterministic rows.
    rows = ["score,label,age,prior_tb"]
    for i in range(400):
        positive = i % 8 == 0
        score = (0.55 + (i % 40) / 100) if positive else (0.05 + (i % 50) / 100)
        rows.append(f"{score:.2f},{int(positive)},{20 + i % 70},{int(i % 11 == 0)}")
    report = api(doc, "/thresholds/calibrate", {"source": "smoke-test-reader", "csv": "\n".join(rows)})
    chosen = report["all"]["recommended"]
    check(chosen and chosen["sensitivity"] >= 0.9, f"calibration did not recommend a threshold: {report['warnings']}")
    check(
        not any(t["source"] == "smoke-test-reader" for t in api(doc, "/thresholds")),
        "calibration must not save a threshold",
    )
    step(
        f"calibration: {report['all']['n']} rows, AUC {report['all']['auc']}, threshold {chosen['threshold']} "
        f"gives sensitivity {chosen['sensitivity']:.0%} and specificity {chosen['specificity']:.0%}; nothing saved"
    )
    print(f"\nAll checks passed in {time.time() - t0:.0f}s against {SITE}")


if __name__ == "__main__":
    main()
