"""Synchronous SQLAlchemy engine/session for the event-driven domain services.

The domain services consume broker events on a background (synchronous) thread,
so a sync engine is the natural fit. Auth/gateway keep the async engine
(:mod:`common.db`). Both share the same :class:`~common.base.Base` and database.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from common.base import Base  # noqa: F401  (re-exported for convenience)
from common.config import get_settings


def _sync_url():
    """Return the database URL with a synchronous driver (asyncpg -> psycopg2)."""
    return get_settings().database_url.replace("+asyncpg", "+psycopg2")


engine = create_engine(_sync_url(), pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
