"""Capture real screenshots of the app at each step of the launch video, with click points.

    python video/launch/capture.py            (from the repository root)

Drives a local copy of the app with synthetic data and the built-in reader,
and writes build/launch-video/shots/*.png plus meta.json (the centre of every
element the video clicks, in CSS pixels of that screenshot).
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import readme_screenshots as r  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402

OUT = ROOT / "build" / "launch-video" / "shots"
OUT.mkdir(parents=True, exist_ok=True)
DESK = {"width": 1280, "height": 800}
PHONE = {"width": 390, "height": 844}
meta: dict = {"desk": DESK, "phone": PHONE, "points": {}, "scroll": {}}


def settle(page):
    page.wait_for_timeout(450)
    page.evaluate("document.getElementById('toast')?.classList.remove('show')")


def shot(page, name):
    settle(page)
    page.screenshot(path=str(OUT / f"{name}.png"))
    meta["scroll"][name] = page.evaluate("window.scrollY")
    print("shot", name)


def point(page, name, locator):
    box = locator.bounding_box()
    meta["points"][name] = [round(box["x"] + box["width"] / 2, 1), round(box["y"] + box["height"] / 2, 1)]


def scroll_to(page, locator, offset=90):
    locator.evaluate("(el, o) => window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - o)", offset)
    page.wait_for_timeout(200)


def sign_in(browser, url, ids, key, viewport, scale):
    page = browser.new_page(viewport=viewport, device_scale_factor=scale)
    page.goto(url + "/")
    page.locator(f'button[data-id="{ids[f"{key}_id"]}"]').click()
    expect(page.locator("#who")).to_be_visible()
    page.wait_for_selector("h1")
    return page


url, ids, server = r.start_server(Path(tempfile.mkdtemp()))
with sync_playwright() as p:
    b = p.chromium.launch()

    # ---- doctor: new screening, upload, the read ----
    page = sign_in(b, url, ids, "doctor", DESK, 1.5)
    page.goto(url + "/#/screen")
    page.locator("details summary").first.click()
    page.locator("#ref").fill("DEMO-1001")
    page.locator("#pname").fill("Demo Patient")
    page.locator("#age").fill("64")
    page.locator("#register").click()
    expect(page.locator("#chosen")).to_contain_text("Demo Patient")
    page.locator("details summary").first.click()
    page.locator("#file").set_input_files(str(r.SAMPLE))
    page.evaluate("window.scrollTo(0, 0)")
    point(page, "upload", page.locator("#upload"))
    shot(page, "screen-ready")
    page.locator("#upload").click()
    page.locator("#progress a").wait_for(timeout=120_000)
    point(page, "open-case", page.locator("#progress a"))
    shot(page, "screen-done")
    page.locator("#progress a").click()
    expect(page.get_by_role("button", name="Show AI result")).to_be_visible()
    page.locator("img.xray").first.wait_for()
    page.wait_for_load_state("networkidle")
    case_url = page.url
    shot(page, "case-top")
    scroll_to(page, page.get_by_role("heading", name="Image"), 110)
    point(page, "reveal", page.get_by_role("button", name="Show AI result"))
    shot(page, "ai-hidden")
    page.get_by_role("button", name="Show AI result").click()
    page.locator("img.xray").last.wait_for()
    page.wait_for_load_state("networkidle")
    scroll_to(page, page.get_by_role("heading", name="Image"), 110)
    shot(page, "ai-shown")
    scroll_to(page, page.get_by_role("heading", name="Your read"), 120)
    point(page, "agree", page.get_by_role("button", name="Agree: refer for confirmatory test"))
    shot(page, "read")
    page.get_by_role("button", name="Agree: refer for confirmatory test").click()
    expect(page.locator("#toast")).to_contain_text("Read recorded")
    page.goto(case_url)
    page.reload()
    expect(page.locator(".case-title")).to_contain_text("Referred")
    page.evaluate("window.scrollTo(0, 0)")
    shot(page, "referred")

    # ---- health worker on a phone ----
    page = sign_in(b, url, ids, "worker", PHONE, 3)
    expect(page.locator("table a[href^='#/case/']").first).to_be_visible()
    point(page, "task", page.locator("table a[href^='#/case/']").first)
    shot(page, "phone-tasks")
    page.locator("table a[href^='#/case/']").first.click()
    expect(page.locator("[data-act]").first).to_be_visible()
    shot(page, "phone-case")
    scroll_to(page, page.get_by_role("heading", name="Next step"), 150)
    point(page, "step", page.locator('[data-act="result_positive"]'))
    shot(page, "phone-step")
    page.locator('[data-act="result_positive"]').click()
    expect(page.locator(".case-title")).to_contain_text("Confirmed")
    page.evaluate("window.scrollTo(0, 0)")
    shot(page, "phone-confirmed")

    # ---- programme officer: a lost case, the dashboard, calibration ----
    page = sign_in(b, url, ids, "officer", DESK, 1.5)
    page.goto(url + "/#/cases?state=lost")
    page.locator("table a[href^='#/case/']").first.click()
    expect(page.locator("[data-act]").first).to_be_visible()
    shot(page, "lost")
    page.goto(url + "/#/dashboard")
    page.wait_for_selector(".funnel")
    shot(page, "dashboard")
    page.get_by_role("link", name="Site settings").click()
    expect(page.get_by_role("heading", name="Thresholds")).to_be_visible()
    shot(page, "thresholds")
    page.locator("#calSrc").fill("partner-reader-v2")
    page.get_by_role("button", name="Load synthetic example").click()
    page.get_by_role("button", name="Analyse").click()
    page.wait_for_selector("#calOut h3")
    scroll_to(page, page.locator("#calOut h3"), 100)
    shot(page, "calibration")
    b.close()
server.should_exit = True
(OUT / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
print(json.dumps(meta["points"]))
