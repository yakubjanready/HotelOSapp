"""SQLAlchemy ORM models for the HotelOS domain (PostgreSQL).

Money is stored as ``Numeric(10, 2)``. UUID primary keys are used for rows that
are referenced across service boundaries by id.
"""

import datetime as dt
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from common.base import Base


def _utcnow():
    return dt.datetime.now(dt.timezone.utc)


# ---------------------------------------------------------------------------
# Reception-owned: room_types, rooms, guests, reservations, charges
# ---------------------------------------------------------------------------
class RoomType(Base):
    """A bookable room category with a base nightly price."""

    __tablename__ = "room_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    base_price: Mapped[float] = mapped_column(Numeric(10, 2))
    capacity: Mapped[int] = mapped_column(Integer, default=2)


class Room(Base):
    """A physical room; ``room_no`` is the natural key used across the system."""

    __tablename__ = "rooms"

    room_no: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    room_type_code: Mapped[str] = mapped_column(ForeignKey("room_types.code"), index=True)
    floor: Mapped[int] = mapped_column(Integer)
    near_elevator: Mapped[bool] = mapped_column(Boolean, default=False)
    # Quiet zone: away from the elevator, stairwell, and emergency exit.
    quiet_zone: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="clean", index=True)
    last_cleaned_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class Guest(Base):
    """A guest profile. ``document_id`` is sensitive and never leaves the backend."""

    __tablename__ = "guests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    document_id: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Reservation(Base):
    """A stay: which guest is (or was) in which room, and the agreed rate."""

    __tablename__ = "reservations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    guest_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("guests.id"), index=True)
    room_no: Mapped[int] = mapped_column(ForeignKey("rooms.room_no"), index=True)
    check_in: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    check_out: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    nightly_rate: Mapped[float] = mapped_column(Numeric(10, 2))
    discount_rate: Mapped[float] = mapped_column(Numeric(5, 4), default=0)
    status: Mapped[str] = mapped_column(String(20), default="in_house", index=True)
    # Temporary guest account issued at check-in (auth-owned user id + login),
    # so check-out can deactivate it and the guest portal can scope to this row.
    guest_user_id: Mapped[str | None] = mapped_column(String(64), index=True)
    guest_login: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Charge(Base):
    """A line item posted to a reservation's folio (room service, minibar, …)."""

    __tablename__ = "charges"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reservation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    description: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Payment(Base):
    """A payment recorded against a reservation's folio (billing-owned)."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reservation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(8), default="usd")
    status: Mapped[str] = mapped_column(String(20))  # succeeded / pending / failed
    provider: Mapped[str] = mapped_column(String(20))  # stripe / mock
    provider_ref: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# Room-service-owned: menu_items, orders, order_items
# ---------------------------------------------------------------------------
class MenuItem(Base):
    """A purchasable food/drink item."""

    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(40))
    price: Mapped[float] = mapped_column(Numeric(10, 2))
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    image_url: Mapped[str | None] = mapped_column(String(300))


class Order(Base):
    """A room-service order moving through its lifecycle."""

    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    room_no: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(20), default="received", index=True)
    total: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class OrderItem(Base):
    """A line on an order."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    menu_code: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))


# ---------------------------------------------------------------------------
# Maintenance-owned: technicians, maintenance_requests
# ---------------------------------------------------------------------------
class Technician(Base):
    """A maintenance technician and their availability."""

    __tablename__ = "technicians"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)


class MaintenanceRequest(Base):
    """A reported maintenance issue with an urgency and lifecycle status."""

    __tablename__ = "maintenance_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    room_no: Mapped[int] = mapped_column(Integer, index=True)
    urgency: Mapped[str] = mapped_column(String(20), index=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    technician_code: Mapped[str | None] = mapped_column(String(20))
    photo_media_id: Mapped[str | None] = mapped_column(String(64))  # optional proof on resolve
    reported_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# Concierge-owned: concierge_requests
# ---------------------------------------------------------------------------
class ConciergeRequest(Base):
    """A guest service request (spa, restaurant, transport, wake-up, …)."""

    __tablename__ = "concierge_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    room_no: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    details: Mapped[str] = mapped_column(String(280), default="")
    status: Mapped[str] = mapped_column(String(20), default="requested", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# Notifications-owned: notifications
# ---------------------------------------------------------------------------
class Notification(Base):
    """An outbound notification (email/SMS/in-app) and its delivery status."""

    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    channel: Mapped[str] = mapped_column(String(10))  # email / sms / inapp
    recipient: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(160), default="")
    body: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20))  # sent / failed
    provider: Mapped[str] = mapped_column(String(20))  # sendgrid / twilio / mock
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# Housekeeping-owned: housekeeping_tasks
# ---------------------------------------------------------------------------
class HousekeepingTask(Base):
    """A cleaning task for a room."""

    __tablename__ = "housekeeping_tasks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    room_no: Mapped[int] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(20), default="assigned", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(64), index=True)  # cleaner user id
    assigned_to_name: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    deadline: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    photo_media_id: Mapped[str | None] = mapped_column(String(64))  # mandatory on completion
    overdue_warned: Mapped[bool] = mapped_column(Boolean, default=False)  # auto-warned past 1h
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


# ---------------------------------------------------------------------------
# Admin-owned: audit_logs, settings
# ---------------------------------------------------------------------------
class AuditLog(Base):
    """A security audit entry: who did what (mutating request), when."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str | None] = mapped_column(String(64))
    user_role: Mapped[str | None] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(10))  # HTTP method
    path: Mapped[str] = mapped_column(String(200))
    status_code: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class Setting(Base):
    """A single key/value configuration setting."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(300), default="")


class StaffShift(Base):
    """A staff attendance record: a clock-in, an optional clock-out, and a reason."""

    __tablename__ = "staff_shifts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    staff_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(50))
    clock_in: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    clock_out: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class StaffWarning(Base):
    """An append-only warning a manager issues to a staff member."""

    __tablename__ = "staff_warnings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String(64), index=True)  # the warned staff
    staff_name: Mapped[str] = mapped_column(String(120))
    issued_by: Mapped[str] = mapped_column(String(64))
    issued_by_name: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


# ---------------------------------------------------------------------------
# Media-owned: media_assets (immutable photo evidence)
# ---------------------------------------------------------------------------
class MediaAsset(Base):
    """An uploaded photo (task evidence). Append-only: never updated or deleted.

    ``object_key`` is the key in the storage backend (MinIO bucket or local
    volume); ``owner_id`` is the uploading staff member's user id.
    """

    __tablename__ = "media_assets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    content_type: Mapped[str] = mapped_column(String(60))
    byte_size: Mapped[int] = mapped_column(Integer)
    object_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


# ---------------------------------------------------------------------------
# Video-owned: video_sessions
# ---------------------------------------------------------------------------
class VideoSession(Base):
    """A video call session (LiveKit room) and its participants/timing."""

    __tablename__ = "video_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    room: Mapped[str] = mapped_column(String(120), index=True)
    caller: Mapped[str] = mapped_column(String(120))
    target_role: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
