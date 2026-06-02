"""Async SQLAlchemy engine, session factory, and declarative base for HotelOS.

Each service owns its own tables (the "ownership principle") but shares this
engine/session plumbing. Use :func:`get_session` as a FastAPI dependency to get
a per-request :class:`AsyncSession`.
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from common.config import get_settings


class Base(DeclarativeBase):
    """Declarative base shared by every ORM model in the system."""


_settings = get_settings()

# The engine is created lazily-connecting: no socket is opened until first use.
engine = create_async_engine(_settings.database_url, pool_pre_ping=True, future=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session():
    """Yield a per-request :class:`AsyncSession` (FastAPI dependency)."""
    async with SessionFactory() as session:
        yield session
