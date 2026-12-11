"""The ticket-sync Lambda, with AWS and the receiver replaced by fakes."""

import json
from io import BytesIO

import pytest

from followthrough.aws import notifier_handler as notifier


class FakeSsm:
    def __init__(self, values):
        self.values = values

    def get_parameters(self, Names, WithDecryption):
        assert WithDecryption
        return {"Parameters": [{"Name": n, "Value": self.values[n]} for n in Names if n in self.values]}


class FakeLambda:
    def __init__(self, feeds):
        self.feeds, self.calls = list(feeds), []

    def invoke(self, FunctionName, Payload):
        self.calls.append(json.loads(Payload))
        return {"Payload": BytesIO(json.dumps(self.feeds.pop(0)).encode())}


CONFIGURED = {
    "/followthrough/jira/webtrigger-url": "https://example.atlassian-dev.net/x/abc",
    "/followthrough/jira/secret": "s3cret",
}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("FOLLOWTHROUGH_API_FUNCTION", "api")
    monkeypatch.setenv("FOLLOWTHROUGH_SITE_URL", "https://site.example/")


def test_does_nothing_until_configured():
    assert notifier.sync(FakeSsm({}), FakeLambda([])) == {"skipped": "ticket sync is not configured"}


def test_refuses_a_plain_http_receiver():
    ssm = FakeSsm({**CONFIGURED, "/followthrough/jira/webtrigger-url": "http://insecure.example/x"})
    with pytest.raises(ValueError, match="https"):
        notifier.sync(ssm, FakeLambda([]))


def test_sends_changes_from_the_receivers_cursor_in_batches():
    posts = []

    def post(url, secret, body):
        posts.append((url, secret, body))
        return {"cursor": 40} if body["op"] == "cursor" else {"ok": True}

    case = {"case_id": 7, "state": "flagged"}
    api = FakeLambda([{"cases": [case], "cursor": 55, "more": True}, {"cases": [], "cursor": 55, "more": False}])
    assert notifier.sync(FakeSsm(CONFIGURED), api, post) == {"cases_sent": 1, "cursor": 55}
    assert [c["after_event_id"] for c in api.calls] == [40, 55]  # resumes where the receiver left off
    url, secret, body = posts[1]
    assert (url, secret) == (CONFIGURED["/followthrough/jira/webtrigger-url"], "s3cret")
    assert body == {"op": "upsert", "cases": [case], "cursor": 55, "site_url": "https://site.example/"}


def test_a_refused_batch_is_an_error_so_it_is_retried():
    def post(url, secret, body):
        return {"cursor": 0} if body["op"] == "cursor" else {"ok": False, "error": "no service desk"}

    api = FakeLambda([{"cases": [{"case_id": 1}], "cursor": 3, "more": False}])
    with pytest.raises(RuntimeError, match="refused"):
        notifier.sync(FakeSsm(CONFIGURED), api, post)
