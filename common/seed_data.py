"""Seed inventory for HotelOS development and demos.

:func:`build_rooms` returns a *fresh* list of 10 :class:`Room` objects (two
floors, mixed types, all CLEAN, varied "last cleaned" times) and
:func:`build_technicians` a fresh list of maintenance technicians. Both are
called when the Reception and Maintenance services start, so each service owns
a private, mutable copy of the seed data. Timestamps derive from a fixed
reference instant, keeping the seed deterministic.

Example::

    from common.seed_data import build_rooms, build_technicians

    print(len(build_rooms()), "rooms,", len(build_technicians()), "technicians")
"""

from datetime import datetime, timedelta

from common.constants import (
    ROOM_CLEAN,
    ROOM_TYPE_ACCESSIBLE,
    ROOM_TYPE_DOUBLE,
    ROOM_TYPE_SINGLE,
    ROOM_TYPE_SUITE,
)
from common.models import Room
from common.staff import Technician

# Fixed reference instant so seeded "last cleaned" times are reproducible.
_REFERENCE_TIME = datetime(2026, 5, 1, 12, 0, 0)

# 10 rooms across 2 floors, all CLEAN. Columns:
# (room_no, room_type, floor, near_elevator, cleaned_days_ago)
_ROOM_SPECS = (
    (101, ROOM_TYPE_SINGLE, 1, True, 5),
    (102, ROOM_TYPE_DOUBLE, 1, True, 8),
    (103, ROOM_TYPE_SUITE, 1, False, 2),
    (104, ROOM_TYPE_ACCESSIBLE, 1, True, 6),
    (105, ROOM_TYPE_SINGLE, 1, False, 3),
    (201, ROOM_TYPE_DOUBLE, 2, True, 10),
    (202, ROOM_TYPE_SUITE, 2, False, 4),
    (203, ROOM_TYPE_SINGLE, 2, True, 7),
    (204, ROOM_TYPE_DOUBLE, 2, False, 9),
    (205, ROOM_TYPE_ACCESSIBLE, 2, True, 1),
)

# (staff_id, name) for the seed maintenance technicians (all start available).
_TECHNICIAN_SPECS = (
    ("T1", "Carol"),
    ("T2", "Dave"),
    ("T3", "Erin"),
)


def build_rooms():
    """Return a fresh list of 10 seed :class:`Room` objects, all CLEAN."""
    rooms = []
    for room_no, room_type, floor, near_elevator, days_ago in _ROOM_SPECS:
        cleaned_at = _REFERENCE_TIME - timedelta(days=days_ago)
        rooms.append(
            Room(
                room_no,
                room_type,
                floor,
                near_elevator=near_elevator,
                status=ROOM_CLEAN,
                last_cleaned_at=cleaned_at,
            )
        )
    return rooms


def build_technicians():
    """Return a fresh list of seed :class:`Technician` objects (all available)."""
    return [Technician(staff_id, name) for staff_id, name in _TECHNICIAN_SPECS]
