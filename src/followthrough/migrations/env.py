"""Alembic environment. Always runs on a connection supplied by followthrough.migrate."""

from alembic import context

from followthrough.models import Base

connection = context.config.attributes.get("connection")
if connection is None:  # pragma: no cover - only reachable when misused
    raise RuntimeError("run migrations through followthrough.migrate, not the alembic CLI")

context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    render_as_batch=connection.dialect.name == "sqlite",  # SQLite needs table rebuilds for ALTERs
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
