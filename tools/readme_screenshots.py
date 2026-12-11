"""Take the README screenshots from the real web app with synthetic demo data.

    python tools/readme_screenshots.py            # writes docs/images/*.png

Needs the e2e extra: pip install -e ".[e2e]" && playwright install chromium
"""

from __future__ import annotations

import socket
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import Browser, Page, expect, sync_playwright

from followthrough import demo
from followthrough.api import create_app
from followthrough.config import Settings
from followthrough.db import make_engine

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
MODEL = ROOT / "build" / "model"  # tools/export_model.py build/model
SAMPLE = ROOT / ".cache" / "samples" / "nih_00000001_000.png"  # public NIH ChestX-ray14 image


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def start_server(tmp: Path) -> tuple[str, dict[str, int], uvicorn.Server]:
    engine = make_engine(f"sqlite:///{tmp / 'demo.db'}")
    cfg = Settings(
        auth_mode="dev",
        database_url=None,
        db_host=None,
        db_name="",
        db_user="",
        region="ap-south-1",
        storage=f"local:{tmp / 'files'}",
        model_dir=str(MODEL) if MODEL.exists() else None,
        frontend_dir=str(ROOT / "frontend"),
    )
    app = create_app(cfg, engine=engine)
    with app.state.session_factory() as s:
        ids = demo.seed_session(s, people=40)
        s.commit()
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    threading.Thread(target=server.run, daemon=True).start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("server did not start")
        time.sleep(0.05)
    return f"http://127.0.0.1:{port}", ids, server


def sign_in(browser: Browser, url: str, ids: dict[str, int], key: str, *, phone: bool = False) -> Page:
    """A fresh browser session signed in as one demo staff member."""
    if phone:
        page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    else:
        page = browser.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=1.5)
    page.goto(url + "/")
    page.locator(f'button[data-id="{ids[f"{key}_id"]}"]').click()
    expect(page.locator("#who")).to_contain_text("demo", ignore_case=True)
    return page


def shot(page: Page, name: str, *, full_page: bool = False) -> None:
    page.wait_for_timeout(400)  # let charts and fonts settle
    page.evaluate("document.getElementById('toast')?.remove()")
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full_page)
    print("wrote", OUT / f"{name}.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        url, ids, server = start_server(Path(tmp))
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch()

                page = sign_in(browser, url, ids, "doctor")
                if MODEL.exists() and SAMPLE.exists():
                    # A real public X-ray scored by the built-in reader, with its heatmap.
                    page.goto(url + "/#/screen")
                    page.locator("details summary").first.click()
                    page.locator("#ref").fill("DEMO-1001")
                    page.locator("#pname").fill("Demo Patient")
                    page.locator("#age").fill("58")
                    page.locator("#register").click()
                    expect(page.locator("#chosen")).to_contain_text("Demo Patient")
                    page.locator("#file").set_input_files(str(SAMPLE))
                    page.locator("#upload").click()
                    page.locator("#progress a").click(timeout=120_000)
                else:
                    expect(page.get_by_role("heading", name="Waiting on you")).to_be_visible()
                    page.locator("table a[href^='#/case/']").first.click()
                page.get_by_role("button", name="Show AI result").click()
                page.locator("img.xray").last.wait_for()
                page.wait_for_load_state("networkidle")
                shot(page, "doctor-read", full_page=True)

                page = sign_in(browser, url, ids, "worker")
                page.locator("table a[href^='#/case/']").first.click()
                expect(page.locator("[data-act]").first).to_be_visible()
                shot(page, "health-worker-case", full_page=True)

                page = sign_in(browser, url, ids, "worker", phone=True)
                expect(page.locator("table a[href^='#/case/']").first).to_be_visible()
                shot(page, "phone-tasks")

                page = sign_in(browser, url, ids, "officer")
                page.goto(url + "/#/dashboard")
                page.wait_for_load_state("networkidle")
                shot(page, "dashboard")

                page.get_by_role("link", name="Site settings").click()
                expect(page.get_by_role("heading", name="Calibrate a threshold")).to_be_visible()
                page.locator("#calSrc").fill("partner-reader-v2")
                page.get_by_role("button", name="Load synthetic example").click()
                page.get_by_role("button", name="Analyse").click()
                page.wait_for_load_state("networkidle")
                page.locator("#calOut h3").evaluate('h => h.scrollIntoView({block: "start"})')
                shot(page, "calibration")
                browser.close()
        finally:
            server.should_exit = True


if __name__ == "__main__":
    main()
