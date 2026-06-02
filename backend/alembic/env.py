"""Alembic environment (async). URL and metadata come from the app config.

Importing the models registers their tables on ``Base.metadata`` so that
``--autogenerate`` can diff against the live database.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

import auth.models  # noqa: F401  (register Auth tables on Base.metadata)
import domain.models  # noqa: F401  (register domain tables on Base.metadata)
from common.config import get_settings
from common.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
_DB_URL = get_settings().database_url


def run_migrations_offline():
    """Emit SQL without a DB connection (alembic upgrade --sql)."""
    context.configure(
        url=_DB_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def _run_migrations_online():
    engine = create_async_engine(_DB_URL, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(_run_migrations_online())
