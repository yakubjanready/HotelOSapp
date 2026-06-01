"""Seed inventory for HotelOS development and demos.

:func:`build_rooms` returns a *fresh* list of :class:`Room` objects every call,
so a service can own a private, mutable copy of the inventory. Timestamps are
derived from a fixed reference instant, keeping the seed deterministic.

Example::

    from common.seed_data import build_rooms

    inventory = build_rooms()
    print(len(inventory), "rooms")
"""

from datetime import datetime, timedelta

from common.constants import (
    ROOM_CLEAN,
    ROOM_DIRTY,
    ROOM_MAINTENANCE,
    ROOM_TYPE_ACCESSIBLE,
    ROOM_TYPE_DOUBLE,
    ROOM_TYPE_SINGLE,
    ROOM_TYPE_SUITE,
)
from common.models import Room
from common.staff import Technician

# Fixed reference instant so seeded "last cleaned" times are reproducible.
_REFERENCE_TIME = datetime(2026, 5, 1, 12, 0, 0)

# (staff_id, name) for the seed maintenance technicians (all start available).
_TECHNICIAN_SPECS = (
    ("T1", "Carol"),
    ("T2", "Dave"),
)

# (room_no, room_type, floor, near_elevator, status, cleaned_days_ago)
_ROOM_SPECS = (
    (101, ROOM_TYPE_SINGLE, 1, True, ROOM_CLEAN, 5),
    (102, ROOM_TYPE_SINGLE, 1, False, ROOM_CLEAN, 2),
    (103, ROOM_TYPE_DOUBLE, 1, True, ROOM_CLEAN, 8),
    (104, ROOM_TYPE_SUITE, 1, False, ROOM_CLEAN, 1),
    (105, ROOM_TYPE_SINGLE, 1, True, ROOM_DIRTY, None),
    (201, ROOM_TYPE_SINGLE, 2, False, ROOM_CLEAN, 10),
    (202, ROOM_TYPE_DOUBLE, 2, True, ROOM_CLEAN, 3),
    (203, ROOM_TYPE_SUITE, 2, False, ROOM_MAINTENANCE, None),
    (204, ROOM_TYPE_ACCESSIBLE, 2, True, ROOM_CLEAN, 4),
    (205, ROOM_TYPE_DOUBLE, 2, False, ROOM_CLEAN, 6),
    (301, ROOM_TYPE_SINGLE, 3, True, ROOM_CLEAN, 7),
    (302, ROOM_TYPE_SUITE, 3, False, ROOM_CLEAN, 9),
    (303, ROOM_TYPE_ACCESSIBLE, 3, True, ROOM_CLEAN, 2),
    (304, ROOM_TYPE_DOUBLE, 3, False, ROOM_DIRTY, None),
)


def build_rooms():
    """Return a fresh list of seed :class:`Room` objects across floors/types."""
    rooms = []
    for room_no, room_type, floor, near_elevator, status, days_ago in _ROOM_SPECS:
        cleaned_at = None if days_ago is None else _REFERENCE_TIME - timedelta(days=days_ago)
        rooms.append(Room(room_no, room_type, floor, near_elevator=near_elevator,
                          status=status, last_cleaned_at=cleaned_at))
    return rooms


def build_technicians():
    """Return a fresh list of seed :class:`Technician` objects (all available)."""
    return [Technician(staff_id, name) for staff_id, name in _TECHNICIAN_SPECS]
