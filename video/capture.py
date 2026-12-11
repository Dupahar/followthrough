"""Capture extra screens for the long video from the real app with synthetic data.

    python video/capture.py     (run from the repository root)
"""
import sys, tempfile
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tools"))
import readme_screenshots as r  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402

OUT = Path(__file__).resolve().parent / "public"


def shot(page, name, full=False):
    page.wait_for_timeout(450)
    page.evaluate("document.getElementById('toast')?.classList.remove('show')")
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
    print("wrote", name)


url, ids, server = r.start_server(Path(tempfile.mkdtemp()))
with sync_playwright() as p:
    b = p.chromium.launch()

    page = r.sign_in(b, url, ids, "doctor")
    expect(page.get_by_role("heading", name="Waiting on you")).to_be_visible()
    shot(page, "doctor-tasks")
    page.goto(url + "/#/screen")
    page.locator("details summary").first.click()
    page.locator("#ref").fill("DEMO-1001"); page.locator("#pname").fill("Demo Patient"); page.locator("#age").fill("64")
    page.locator("#register").click()
    expect(page.locator("#chosen")).to_contain_text("Demo Patient")
    page.locator("details summary").first.click()
    page.locator("#file").set_input_files(str(r.SAMPLE))
    page.locator("#upload").click()
    page.locator("#progress a").wait_for(timeout=120_000)
    page.evaluate("window.scrollTo(0,0)")
    shot(page, "new-screening")
    page.locator("#progress a").click()
    expect(page.get_by_role("button", name="Show AI result")).to_be_visible()
    page.locator("img.xray").first.wait_for(); page.wait_for_load_state("networkidle")
    shot(page, "ai-hidden")
    page.get_by_role("button", name="Show AI result").click()
    page.locator("img.xray").last.wait_for(); page.wait_for_load_state("networkidle")
    shot(page, "ai-shown")

    page = r.sign_in(b, url, ids, "worker")
    page.locator("table a[href^='#/case/']").first.click()
    expect(page.locator("#tpl")).to_be_visible()
    page.locator("#tpl").select_option("reminder_en")
    page.locator('[data-field="clinic"]').fill("City Health Centre")
    page.locator('[data-field="place"]').fill("Room 4")
    page.locator('[data-field="date"]').fill("Monday")
    page.locator('[data-field="phone"]').fill("0000")
    page.locator("#queue").click()
    expect(page.locator(".message")).to_be_visible()
    page.locator(".message").evaluate("m => m.closest('.card').scrollIntoView({block:'start'})")
    page.evaluate("window.scrollBy(0,-90)")
    shot(page, "message-queued")

    page = r.sign_in(b, url, ids, "officer")
    page.goto(url + "/#/cases?state=lost")
    expect(page.locator("table a[href^='#/case/']").first).to_be_visible()
    shot(page, "cases-lost")
    page.locator("table a[href^='#/case/']").first.click()
    expect(page.locator("[data-act]").first).to_be_visible()
    shot(page, "lost-case")
    page.goto(url + "/#/site")
    expect(page.get_by_role("heading", name="Thresholds")).to_be_visible()
    shot(page, "thresholds")
    b.close()
server.should_exit = True
