"""Engine and session setup: SQLite locally, Aurora PostgreSQL on AWS."""

from __future__ import annotations

import ssl
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from followthrough.models import Base

DEFAULT_DATABASE_URL = "sqlite:///./followthrough.db"
# Amazon RDS CA bundle, copied into the Lambda package by the build script.
RDS_CA_BUNDLE = Path(__file__).with_name("rds-global-bundle.pem")


def make_engine(url: str = DEFAULT_DATABASE_URL, *, create_tables: bool = True) -> Engine:
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            # One shared connection so every session sees the same in-memory DB.
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_conn, _record) -> None:  # pragma: no cover - trivial
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    if create_tables:
        Base.metadata.create_all(engine)
    return engine


def make_iam_engine(*, host: str, database: str, user: str, region: str, port: int = 5432) -> Engine:
    """Aurora PostgreSQL with IAM authentication.

    A fresh 15-minute auth token is signed locally for each new connection, so
    no password is stored anywhere and no network call is needed to get one.
    Tables are not created here; run the "migrate" job once after deploying.
    """
    import boto3

    rds = boto3.client("rds", region_name=region)
    ctx = ssl.create_default_context(cafile=str(RDS_CA_BUNDLE))
    engine = create_engine(
        f"postgresql+pg8000://{user}@{host}:{port}/{database}",
        connect_args={"ssl_context": ctx, "timeout": 25},
        # One connection per Lambda instance; concurrency is capped in the stack.
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
        pool_recycle=600,
    )

    @event.listens_for(engine, "do_connect")
    def _inject_token(_dialect, _conn_rec, _cargs, cparams) -> None:
        cparams["password"] = rds.generate_db_auth_token(DBHostname=host, Port=port, DBUsername=user, Region=region)

    return engine


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(bind=engine, expire_on_commit=False)
