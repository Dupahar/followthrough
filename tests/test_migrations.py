"""The migrations are the source of truth for the schema; keep them in step with the models."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from followthrough.migrate import BASELINE, current, upgrade
from followthrough.models import Base


def test_migrations_reach_head_and_match_models(engine):
    assert current(engine) is not None
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    assert diff == [], f"models and migrations differ; run `python -m followthrough.migrate revision`: {diff}"


def test_upgrade_is_idempotent(engine):
    before = current(engine)
    assert upgrade(engine) == before


def test_database_created_before_migrations_is_adopted(tmp_path):
    # A database made by create_all (as v0.2 did) has tables but no alembic_version.
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    baseline_tables = {"sites", "staff", "persons", "studies", "ai_results", "cases", "events", "messages"}
    Base.metadata.create_all(engine, tables=[t for name, t in Base.metadata.tables.items() if name in baseline_tables])
    Base.metadata.create_all(engine)  # remaining baseline tables
    assert current(engine) is None
    upgrade(engine)
    assert current(engine) is not None
    with engine.connect() as conn:
        assert "alembic_version" in inspect(conn).get_table_names()
        assert conn.exec_driver_sql("SELECT count(*) FROM sites").scalar() == 0
    engine.dispose()
    assert BASELINE == "0001"
