"""The dataset downloader must never damage a partial download."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import fetch_tb_datasets as fetch


class Response(io.BytesIO):
    def __init__(self, body: bytes, status: int, headers: dict[str, str]):
        super().__init__(body)
        self.status, self.headers = status, headers

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def serve(monkeypatch, body, status, headers, seen=None):
    def urlopen(request, timeout=None):
        if seen is not None:
            seen.append(request.headers.get("Range"))
        return Response(body, status, headers)

    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)


@pytest.fixture
def partial(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "MIN_BYTES", 10)
    part = tmp_path / "shenzhen.part"
    part.write_bytes(b"PK" + b"x" * 98)  # 100 bytes already downloaded
    return tmp_path / "shenzhen.zip", part


def test_an_html_error_page_with_status_200_leaves_the_partial_file_alone(partial, monkeypatch):
    # What the NLM server did on 2026-12-11: an error page, status 200, in answer to a resume request.
    dest, part = partial
    page = b"<!DOCTYPE html><title>There seems to be an error</title>"
    serve(monkeypatch, page, 200, {"Content-Type": "text/html", "Content-Length": str(len(page))})
    with pytest.raises(fetch.NotTheArchive, match="text/html"):
        fetch.fetch("https://example.org/x.zip", dest)
    assert part.read_bytes() == b"PK" + b"x" * 98 and not dest.exists()


def test_a_server_that_ignores_the_resume_does_not_overwrite(partial, monkeypatch):
    dest, part = partial
    serve(monkeypatch, b"PK" + b"y" * 500, 200, {"Content-Type": "application/zip", "Content-Length": "502"})
    with pytest.raises(fetch.NotTheArchive, match="ignored the resume"):
        fetch.fetch("https://example.org/x.zip", dest)
    assert part.stat().st_size == 100


def test_resume_appends_and_finishes_only_when_complete(partial, monkeypatch):
    dest, part = partial
    seen: list = []
    headers = {"Content-Type": "application/zip", "Content-Length": "50"}
    serve(monkeypatch, b"z" * 20, 206, headers, seen)  # the connection drops 30 bytes short
    with pytest.raises(ConnectionError, match="dropped at 120 of 150"):
        fetch.fetch("https://example.org/x.zip", dest)
    assert seen == ["bytes=100-"] and part.stat().st_size == 120 and not dest.exists()
    serve(monkeypatch, b"z" * 30, 206, {**headers, "Content-Length": "30"}, seen)
    fetch.fetch("https://example.org/x.zip", dest)
    assert seen[-1] == "bytes=120-" and dest.stat().st_size == 150 and not part.exists()


def test_a_finished_file_that_is_not_a_zip_is_not_accepted(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "MIN_BYTES", 10)
    serve(monkeypatch, b"not a zip at all", 200, {"Content-Type": "application/octet-stream", "Content-Length": "16"})
    with pytest.raises(fetch.NotTheArchive, match="not a zip"):
        fetch.fetch("https://example.org/x.zip", tmp_path / "d.zip")
    assert not (tmp_path / "d.zip").exists()
