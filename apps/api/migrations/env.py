"""Deployment-only Alembic entry point; runtime credentials cannot run migrations."""

import os

from alembic import context
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

url = os.environ.get("DLRBVP_MIGRATION_URL")
if not url:
    raise RuntimeError("DLRBVP_MIGRATION_URL must identify the separate migration account")
if context.is_offline_mode():
    raise RuntimeError("Use reviewed revisions with the online guarded migration runner")

engine = create_engine(url, poolclass=NullPool, hide_parameters=True)
with engine.connect() as connection:
    role = connection.execute(text("SELECT current_user")).scalar_one()
    if role != "dlrbvp_migrator":
        raise RuntimeError("Migrations require dlrbvp_migrator, never API or superuser credentials")
    connection.execute(text("SELECT pg_advisory_lock(1936483436, 5)"))
    connection.execute(text("SET ROLE dlrbvp_owner"))
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS foundation AUTHORIZATION dlrbvp_owner"))
    connection.execute(text("REVOKE ALL ON SCHEMA foundation FROM PUBLIC"))
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=None,
        include_schemas=True,
        version_table_schema="foundation",
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
