"""Read-only reference helpers backed by the rooms table (sync engine).

The rooms table is the single source of truth for the building's inventory.
Services that do not own rooms read from here for validation; the dashboard
reads here to seed its initial view. Writes still go only through the owner
(reception).
"""

import datetime as dt
import uuid

from sqlalchemy import select

from common.constants import TASK_ACTIVE_STATES, TASK_CLEANING
from common.db_sync import SessionLocal
from domain.models import Guest, HousekeepingTask, Reservation, Room


def room_numbers():
    """Return the set of all valid room numbers."""
    with SessionLocal() as session:
        return set(session.scalars(select(Room.room_no)).all())


def active_cleaning_tasks():
    """Return active cleaning-task views for the dashboard's initial snapshot."""
    now = dt.datetime.now(dt.timezone.utc)
    with SessionLocal() as session:
        tasks = session.scalars(
            select(HousekeepingTask)
            .where(HousekeepingTask.status.in_(TASK_ACTIVE_STATES))
            .order_by(HousekeepingTask.created_at)
        ).all()
        return [
            {
                "task_id": str(t.id),
                "room_no": t.room_no,
                "status": t.status,
                "assigned_to": t.assigned_to,
                "assigned_to_name": t.assigned_to_name,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "deadline": t.deadline.isoformat() if t.deadline else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "photo_media_id": t.photo_media_id,
                "overdue": (
                    t.status == TASK_CLEANING and t.deadline is not None and now > t.deadline
                ),
            }
            for t in tasks
        ]


def staff_directory():
    """Return a read-only directory of all staff users (no guests)."""
    from auth.models import Role, User  # local import: avoids a hard auth dependency

    with SessionLocal() as session:
        rows = session.execute(
            select(User.id, User.full_name, User.email, Role.name, Role.label, User.is_active)
            .join(Role, Role.id == User.role_id)
            .where(Role.name != "guest")
            .order_by(Role.label, User.full_name)
        ).all()
    return [
        {
            "id": str(uid),
            "name": name,
            "email": email,
            "role": role_name,
            "role_label": role_label,
            "is_active": is_active,
        }
        for uid, name, email, role_name, role_label, is_active in rows
    ]


def staff_identity(user_id):
    """Return (full_name, role_name, role_label) for a user id, or None."""
    from auth.models import Role, User  # local import: avoids a hard auth dependency

    try:
        key = uuid.UUID(str(user_id))
    except (ValueError, TypeError):
        return None
    with SessionLocal() as session:
        row = session.execute(
            select(User.full_name, Role.name, Role.label)
            .join(Role, Role.id == User.role_id)
            .where(User.id == key)
        ).first()
    return tuple(row) if row else None


def room_for_guest_user(user_id):
    """Return the room number of a guest's active stay, or None.

    Used to scope a guest's actions to their own room (row-level security):
    the temporary guest account is linked to its reservation via
    ``guest_user_id`` at check-in.
    """
    if not user_id:
        return None
    with SessionLocal() as session:
        return session.scalar(
            select(Reservation.room_no).where(
                Reservation.guest_user_id == user_id, Reservation.status == "in_house"
            )
        )


def room_views():
    """Return JSON-safe room dicts for the dashboard's initial state.

    Occupied rooms include the current guest's full name (joined from the active
    reservation) so the board is populated before any live event arrives.
    """
    with SessionLocal() as session:
        rooms = session.scalars(select(Room).order_by(Room.room_no)).all()
        occupants = _active_occupants(session)
        return [_room_view(room, occupants.get(room.room_no)) for room in rooms]


def _active_occupants(session):
    """Map room_no -> (guest_id, full_name) for in-house reservations."""
    rows = session.execute(
        select(Reservation.room_no, Reservation.guest_id, Guest.full_name)
        .join(Guest, Guest.id == Reservation.guest_id)
        .where(Reservation.status == "in_house")
    ).all()
    return {room_no: (str(guest_id), full_name) for room_no, guest_id, full_name in rows}


def _room_view(room, occupant):
    cleaned = room.last_cleaned_at.isoformat() if room.last_cleaned_at else None
    guest_id, guest_name = occupant if occupant else (None, None)
    return {
        "room_no": room.room_no,
        "room_type": room.room_type_code,
        "floor": room.floor,
        "near_elevator": room.near_elevator,
        "quiet_zone": room.quiet_zone,
        "status": room.status,
        "last_cleaned_at": cleaned,
        "guest_id": guest_id,
        "guest_name": guest_name,
    }
