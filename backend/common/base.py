"""Declarative base shared by every ORM model (async and sync engines).

Kept separate from the engine modules so importing the models does not pull in a
particular engine. Auth/gateway use the async engine (:mod:`common.db`); the
event-driven domain services use the sync engine (:mod:`common.db_sync`).
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for every HotelOS ORM model."""
