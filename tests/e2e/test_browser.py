"""Browser tests: the real web app in headless Chromium against a local server.

Run with:  pytest -m e2e tests/e2e   (needs `pip install -e ".[e2e]"` and `playwright install chromium`)
"""

from __future__ import annotations

import re
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

pytest.importorskip("playwright")
import uvicorn
from playwright.sync_api import Page, expect
from sqlalchemy import select

from followthrough import demo
from followthrough import services as svc
from followthrough.api import create_app
from followthrough.config import Settings
from followthrough.db import make_engine
from followthrough.models import Person, Study

pytestmark = pytest.mark.e2e
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


@dataclass
class Server:
    url: str
    ids: dict[str, int]
    session_factory: object


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def server(tmp_path_factory) -> Iterator[Server]:
    root = tmp_path_factory.mktemp("e2e")
    engine = make_engine(f"sqlite:///{root / 'e2e.db'}")
    cfg = Settings(
        auth_mode="dev",
        database_url=None,
        db_host=None,
        db_name="",
        db_user="",
        region="ap-south-1",
        storage=f"local:{root / 'files'}",
        model_dir=None,
        frontend_dir=str(FRONTEND),
    )
    app = create_app(cfg, engine=engine)
    with app.state.session_factory() as s:
        ids = demo.seed_session(s, people=30)
        s.commit()
    port = _free_port()
    uv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not uv.started:
        if time.monotonic() > deadline:  # pragma: no cover - only on a broken server
            raise RuntimeError("test server did not start")
        time.sleep(0.05)
    yield Server(f"http://127.0.0.1:{port}", ids, app.state.session_factory)
    uv.should_exit = True
    thread.join(timeout=10)
    engine.dispose()


@pytest.fixture
def errors(page: Page) -> list[str]:
    """JavaScript errors on the page; every test asserts there are none."""
    seen: list[str] = []
    page.on("pageerror", lambda exc: seen.append(str(exc)))
    page.on("dialog", lambda dialog: (seen.append(f"unexpected dialog: {dialog.message}"), dialog.dismiss()))
    return seen


def sign_in_as(page: Page, server: Server, key: str) -> None:
    page.goto(server.url + "/")
    page.locator(f'button[data-id="{server.ids[f"{key}_id"]}"]').click()
    expect(page.locator("#who")).to_contain_text("demo", ignore_case=True)


def test_doctor_reviews_a_flagged_case(page: Page, server: Server, errors: list[str]) -> None:
    sign_in_as(page, server, "doctor")
    expect(page.get_by_role("heading", name="Waiting on you")).to_be_visible()
    first_case = page.locator("table a[href^='#/case/']").first
    case_link = first_case.get_attribute("href") or ""
    first_case.click()

    # The AI result stays hidden until the doctor asks for it.
    expect(page.get_by_text("Hidden so you can form your own view first")).to_be_visible()
    expect(page.get_by_text("You have not opened the AI result")).to_be_visible()
    page.get_by_role("button", name="Show AI result").click()
    expect(page.get_by_text(re.compile(r"Score \d\.\d\d against threshold"))).to_be_visible()
    expect(page.get_by_text("You opened the AI result before deciding")).to_be_visible()

    # Disagreeing without a reason is refused; with a reason it closes the case.
    page.get_by_role("button", name="Disagree: close case").click()
    expect(page.locator("#toast")).to_contain_text("reason", ignore_case=True)
    page.locator("#reason").fill("Old healed scarring only.")
    page.get_by_role("button", name="Disagree: close case").click()
    expect(page.locator("#toast")).to_contain_text("Read recorded")
    page.goto(server.url + "/" + case_link)
    expect(page.locator(".case-title")).to_contain_text("closed", ignore_case=True)
    assert errors == []


def test_health_worker_records_the_next_step(page: Page, server: Server, errors: list[str]) -> None:
    sign_in_as(page, server, "worker")
    tasks = page.locator("table a[href^='#/case/']")
    expect(tasks.first).to_be_visible()
    tasks.first.click()
    next_step = page.locator("[data-act]").first
    expect(next_step).to_be_visible()
    action = next_step.get_attribute("data-act") or ""
    page.locator("#note").fill("Visited at home")
    next_step.click()
    expect(page.locator("#toast")).to_contain_text("Recorded")
    expect(page.locator("table").last).to_contain_text(action.replace("_", " "))
    assert errors == []


def test_officer_calibrates_and_saves_a_threshold(page: Page, server: Server, errors: list[str]) -> None:
    sign_in_as(page, server, "officer")
    page.get_by_role("link", name="Site settings").click()
    expect(page.get_by_role("heading", name="Calibrate a threshold")).to_be_visible()
    page.locator("#calSrc").fill("partner-reader-v2")
    page.get_by_role("button", name="Load synthetic example").click()
    page.get_by_role("button", name="Analyse").click()

    result = page.locator("#calOut")
    expect(result.get_by_role("heading", name="Result for partner-reader-v2")).to_be_visible()
    expect(result.get_by_role("img", name=re.compile("ROC curve"))).to_be_visible()
    expect(result.locator("tr", has_text="Everyone")).to_be_visible()

    page.get_by_role("button", name='Copy into "Set a new version"').click()
    assert re.fullmatch(r"0\.\d+", page.locator("#tb").input_value())
    assert page.locator("#tnote").input_value().startswith("Calibrated on 1500 people")
    page.get_by_role("button", name="Save threshold").click()
    expect(page.locator("#toast")).to_contain_text("Threshold saved")
    expect(page.locator("tr", has_text="partner-reader-v2")).to_contain_text("in force")
    assert errors == []


def test_bad_calibration_data_shows_the_line(page: Page, server: Server, errors: list[str]) -> None:
    sign_in_as(page, server, "officer")
    page.goto(server.url + "/#/site")
    page.locator("#calCsv").fill("score,label\n0.4,1\nhigh,0\n")
    page.get_by_role("button", name="Analyse").click()
    expect(page.locator("#calOut .error")).to_contain_text("line 3")
    assert errors == []


def test_doctor_uploads_an_xray(page: Page, server: Server, errors: list[str], tmp_path: Path) -> None:
    # Regression: the view picker once shared its id with the page container,
    # so every upload from the web app was refused with "Field required".
    image = tmp_path / "xray.png"
    image.write_bytes(_tiny_png())
    sign_in_as(page, server, "doctor")
    page.get_by_role("link", name="New screening").click()
    page.locator("details summary").first.click()
    page.locator("#ref").fill("UP-1")
    page.locator("#pname").fill("Upload Test")
    page.locator("#register").click()
    expect(page.locator("#chosen")).to_contain_text("Upload Test")
    page.locator("#xrayView").select_option("AP")
    page.locator("#file").set_input_files(str(image))
    page.locator("#upload").click()
    # This test server has no AI reader, so the upload arrives and is then
    # reported as unread; the image and the chosen view are stored.
    expect(page.locator("#progress")).to_contain_text("No AI reader configured")
    with server.session_factory() as s:  # type: ignore[operator]
        person = s.scalars(select(Person).where(Person.external_ref == "UP-1")).one()
        study = s.scalars(select(Study).where(Study.person_id == person.id)).one()
        assert study.view == "AP" and study.image_uri
    assert errors == []


def _tiny_png() -> bytes:
    """A valid 1x1 greyscale PNG."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"\x00\x80")) + chunk(b"IEND", b"")
    )


def test_names_are_shown_as_text_not_html(page: Page, server: Server, errors: list[str]) -> None:
    hostile = '<img src=x onerror="window.__xss=1">Mallory'
    with server.session_factory() as s:  # type: ignore[operator]
        person = svc.register_person(
            s, site_id=server.ids["site_id"], external_ref="XSS-1", display_name=hostile, age_years=40
        )
        study = svc.register_study(s, person_id=person.id, view="PA")
        svc.ingest_ai_result(s, study_id=study.id, source=demo.SOURCE, model_version="t", score=0.99, quality_ok=True)
        s.commit()
    sign_in_as(page, server, "doctor")
    expect(page.get_by_text(hostile)).to_be_visible()
    assert page.evaluate("window.__xss") is None
    assert errors == []


def test_every_page_loads_without_errors(page: Page, server: Server, errors: list[str]) -> None:
    sign_in_as(page, server, "officer")
    for path, heading in [
        ("#/", "Waiting on you"),
        ("#/cases", "Cases at this site"),
        ("#/dashboard", "Follow-through at"),
        ("#/site", "Thresholds"),
    ]:
        page.goto(f"{server.url}/{path}")
        expect(page.get_by_role("heading", name=re.compile(heading)).first).to_be_visible()
    page.goto(f"{server.url}/#/nowhere")
    expect(page.get_by_text("Page not found.")).to_be_visible()
    assert errors == []


def test_public_agent_page_works_without_sign_in(page: Page, server: Server, errors: list[str]) -> None:
    requests: list[str] = []
    page.on("request", lambda r: requests.append(r.url))
    page.goto(server.url + "/agents.html")
    expect(page.get_by_role("heading", name="Followthrough, for people and AI agents")).to_be_visible()
    # The examples run on load: an older person is flagged at the lower threshold.
    expect(page.locator("#triage-out")).to_contain_text("Flagged")
    expect(page.locator("#triage-out")).to_contain_text("age 60 plus rule")
    expect(page.locator("#message-out")).to_contain_text("Not safe to send")
    page.get_by_role("button", name="Try a safe one").click()
    expect(page.locator("#message-out")).to_contain_text("Safe to send.")
    page.locator("#summary-site").select_option("Riverside Clinic")
    expect(page.locator("#summary-out")).to_contain_text("Riverside Clinic")
    expect(page.locator("#workflow-out table")).to_contain_text("Programme officer")
    # A younger person with the same score is routine; the same tools are scriptable.
    page.locator('#triage-form [name="age_years"]').fill("30")
    page.get_by_role("button", name="Explain").click()
    expect(page.locator("#triage-out")).to_contain_text("Routine")
    assert page.evaluate("window.FollowthroughAgent.call('check_message', {text: 'TB'}).safe_to_send") is False
    # The page never calls the Followthrough API, so it cannot reach patient records.
    assert not [u for u in requests if "/api/" in u]
    assert errors == []
