"""Settings, storage back ends, the reader pipeline, the database engines and
the Lambda entry point. Nothing here touches the network: S3 links and RDS
auth tokens are signed locally with dummy credentials."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from botocore.stub import Stubber
from sqlalchemy import create_engine

from followthrough import config, db, migrate, pipeline
from followthrough.storage import MAX_UPLOAD_BYTES, LocalStorage, S3Storage, check_key, make_storage

KEY = "uploads/3/17/abcDEF_123.png"


@pytest.fixture
def aws_dummy_credentials(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIATESTTESTTESTTEST")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", "/nonexistent")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", "/nonexistent")


# --- settings ---------------------------------------------------------------


def _clear_env(monkeypatch):
    for name in (
        "FOLLOWTHROUGH_AUTH",
        "FOLLOWTHROUGH_DB",
        "FOLLOWTHROUGH_DB_HOST",
        "FOLLOWTHROUGH_DB_NAME",
        "FOLLOWTHROUGH_DB_USER",
        "FOLLOWTHROUGH_STORAGE",
        "FOLLOWTHROUGH_MODEL_DIR",
        "FOLLOWTHROUGH_FRONTEND_DIR",
        "AWS_REGION",
        "AWS_DEFAULT_REGION",
    ):
        monkeypatch.delenv(name, raising=False)


def test_local_defaults(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    monkeypatch.chdir(tmp_path)  # no build/model here
    cfg = config.load_settings()
    assert cfg.auth_mode == "dev"
    assert cfg.database_url == "sqlite:///./followthrough.db"
    assert not cfg.uses_iam_db
    assert cfg.region == "ap-south-1"
    assert cfg.storage.startswith("local:")
    assert cfg.model_dir is None
    assert cfg.frontend_dir is not None and cfg.frontend_dir.endswith("frontend")


def test_aws_settings(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("FOLLOWTHROUGH_AUTH", "jwt")
    monkeypatch.setenv("FOLLOWTHROUGH_DB_HOST", "db.example.internal")
    monkeypatch.setenv("FOLLOWTHROUGH_DB", "sqlite://")  # ignored when a host is set
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    monkeypatch.setenv("FOLLOWTHROUGH_MODEL_DIR", "/var/task/model")
    cfg = config.load_settings()
    assert cfg.auth_mode == "jwt" and cfg.uses_iam_db and cfg.database_url is None
    assert cfg.region == "eu-west-1" and cfg.model_dir == "/var/task/model"


def test_unknown_auth_mode_is_refused(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("FOLLOWTHROUGH_AUTH", "none")
    with pytest.raises(ValueError, match="FOLLOWTHROUGH_AUTH"):
        config.load_settings()


def test_settings_are_read_once(monkeypatch):
    config.settings.cache_clear()
    try:
        assert config.settings() is config.settings()
    finally:
        config.settings.cache_clear()


# --- storage ----------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    ["uploads/1/2/../x.png", "other/1/2/x.png", "uploads/1/x.png", "uploads/a/2/x.png", "/uploads/1/2/x.png"],
)
def test_storage_keys_are_checked(bad):
    with pytest.raises(ValueError, match="invalid storage key"):
        check_key(bad)


def test_local_storage_round_trip(tmp_path):
    store = LocalStorage(tmp_path)
    store.put(KEY, b"png-bytes", "image/png")
    assert store.get(KEY) == b"png-bytes"
    assert store.view_url(KEY) == f"/api/local-files/{KEY}"
    assert store.upload_form(KEY, "image/png")["fields"] == {"key": KEY, "Content-Type": "image/png"}


def test_s3_upload_form_is_signed_and_bounded(aws_dummy_credentials):
    store = S3Storage("ft-images", "ap-south-1")
    form = store.upload_form(KEY, "image/jpeg")
    assert form["url"] == "https://ft-images.s3.ap-south-1.amazonaws.com/"
    fields = form["fields"]
    assert fields["key"] == KEY and fields["Content-Type"] == "image/jpeg"
    assert fields["x-amz-algorithm"] == "AWS4-HMAC-SHA256" and fields["x-amz-signature"]
    import base64

    policy = json.loads(base64.b64decode(fields["policy"]))
    assert ["content-length-range", 1, MAX_UPLOAD_BYTES] in policy["conditions"]
    assert {"Content-Type": "image/jpeg"} in policy["conditions"]


def test_s3_view_url_expires(aws_dummy_credentials):
    url = S3Storage("ft-images", "ap-south-1").view_url(KEY)
    parsed = urlparse(url)
    assert parsed.netloc == "ft-images.s3.ap-south-1.amazonaws.com" and parsed.path == f"/{KEY}"
    query = parse_qs(parsed.query)
    assert query["X-Amz-Expires"] == ["600"] and query["X-Amz-Signature"]


def test_s3_refuses_bad_keys_before_signing(aws_dummy_credentials):
    with pytest.raises(ValueError, match="invalid storage key"):
        S3Storage("ft-images", "ap-south-1").view_url("uploads/../../secrets")


def test_s3_put_and_get(aws_dummy_credentials):
    from io import BytesIO

    from botocore.response import StreamingBody

    store = S3Storage("ft-images", "ap-south-1")
    with Stubber(store._s3) as stub:
        stub.add_response(
            "put_object", {}, {"Bucket": "ft-images", "Key": KEY, "Body": b"abc", "ContentType": "image/png"}
        )
        stub.add_response(
            "get_object", {"Body": StreamingBody(BytesIO(b"abc"), 3)}, {"Bucket": "ft-images", "Key": KEY}
        )
        store.put(KEY, b"abc", "image/png")
        assert store.get(KEY) == b"abc"
        stub.assert_no_pending_responses()


def test_make_storage(tmp_path, aws_dummy_credentials):
    assert isinstance(make_storage(f"local:{tmp_path}", "ap-south-1"), LocalStorage)
    assert isinstance(make_storage("s3:bucket-name", "ap-south-1"), S3Storage)
    with pytest.raises(ValueError, match="unknown storage"):
        make_storage("ftp:somewhere", "ap-south-1")


# --- reader pipeline --------------------------------------------------------


@dataclass
class _FakeResult:
    heatmap_png: bytes | None

    def summary(self) -> dict[str, Any]:
        return {"score": 0.7}


class _FakeReader:
    def __init__(self, heatmap: bytes | None) -> None:
        self.heatmap = heatmap
        self.seen: bytes | None = None

    def read(self, data: bytes) -> _FakeResult:
        self.seen = data
        return _FakeResult(self.heatmap)


def test_pipeline_stores_heatmap_next_to_upload(tmp_path):
    store = LocalStorage(tmp_path)
    store.put(KEY, b"image", "image/png")
    reader = _FakeReader(b"heat")
    study_id, summary, heatmap_key = pipeline.read_and_store(reader, store, KEY)
    assert reader.seen == b"image" and study_id == 17 and summary == {"score": 0.7}
    assert heatmap_key == "heatmaps/3/17/abcDEF_123.png" and store.get(heatmap_key) == b"heat"


def test_pipeline_without_heatmap(tmp_path):
    store = LocalStorage(tmp_path)
    store.put(KEY, b"image", "image/png")
    assert pipeline.read_and_store(_FakeReader(None), store, KEY)[2] is None


def test_pipeline_rejects_non_upload_keys():
    with pytest.raises(ValueError, match="not an upload key"):
        pipeline.parse_upload_key("heatmaps/3/17/abc.png")


# --- database engines -------------------------------------------------------


def test_iam_engine_signs_a_token_per_connection(monkeypatch, aws_dummy_credentials):
    monkeypatch.setattr(db.ssl, "create_default_context", lambda **_kw: "tls-context")
    engine = db.make_iam_engine(host="cluster.example.internal", database="ft", user="ft_app", region="ap-south-1")
    try:
        assert engine.url.drivername == "postgresql+pg8000" and engine.url.username == "ft_app"
        assert engine.url.password is None  # no stored password
        cparams: dict[str, Any] = {}
        for listener in engine.dialect.dispatch.do_connect:
            listener(engine.dialect, None, [], cparams)
        token = cparams["password"]
        assert token.startswith("cluster.example.internal:5432/?Action=connect") and "X-Amz-Signature" in token
    finally:
        engine.dispose()


def test_engine_without_migrations_is_empty():
    engine = db.make_engine("sqlite://", create_tables=False)
    try:
        assert migrate.current(engine) is None
    finally:
        engine.dispose()


def test_migrate_cli(tmp_path, capsys):
    url = f"sqlite:///{tmp_path / 'cli.db'}"
    migrate.main([url])
    assert "schema at 0001" in capsys.readouterr().out
    engine = create_engine(url)
    try:
        assert migrate.current(engine) == "0001"
    finally:
        engine.dispose()


# --- Lambda entry point -----------------------------------------------------


def _http_event(path: str) -> dict[str, Any]:
    return {
        "version": "2.0",
        "routeKey": f"GET {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "api.example", "accept": "application/json"},
        "requestContext": {
            "accountId": "000000000000",
            "apiId": "api",
            "domainName": "api.example",
            "domainPrefix": "api",
            "http": {
                "method": "GET",
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.1",
                "userAgent": "t",
            },
            "requestId": "req-1",
            "routeKey": f"GET {path}",
            "stage": "$default",
            "time": "11/Dec/2026:00:00:00 +0000",
            "timeEpoch": 0,
        },
        "isBase64Encoded": False,
    }


@pytest.fixture
def lambda_app(monkeypatch, tmp_path):
    from followthrough.aws import api_handler

    _clear_env(monkeypatch)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FOLLOWTHROUGH_DB", f"sqlite:///{tmp_path / 'lambda.db'}")
    monkeypatch.setenv("FOLLOWTHROUGH_STORAGE", f"local:{tmp_path / 'files'}")
    config.settings.cache_clear()
    api_handler._get_app.cache_clear()
    yield api_handler
    app, _ = api_handler._get_app()
    app.state.engine.dispose()
    api_handler._get_app.cache_clear()
    config.settings.cache_clear()


def test_lambda_serves_http_and_internal_jobs(lambda_app):
    response = lambda_app.handler(_http_event("/api/health"), None)
    assert response["statusCode"] == 200 and json.loads(response["body"])["ok"] is True

    assert lambda_app.handler({"followthrough_internal": "migrate"}, None) == {"ok": True, "schema": "0001"}
    assert lambda_app.handler({"followthrough_internal": "escalate"}, None) == {"changed": []}
    with pytest.raises(ValueError, match="unknown internal job"):
        lambda_app.handler({"followthrough_internal": "drop_everything"}, None)


def test_local_storage_stays_inside_its_folder(tmp_path):
    """Defence in depth behind the key pattern: a symlink can't lead outside the storage folder."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.png").write_bytes(b"secret")
    store_root = tmp_path / "store"
    (store_root / "uploads" / "1").mkdir(parents=True)
    try:
        (store_root / "uploads" / "1" / "2").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks need extra rights on this system")
    with pytest.raises(ValueError, match="invalid storage key"):
        LocalStorage(store_root).get("uploads/1/2/x.png")
