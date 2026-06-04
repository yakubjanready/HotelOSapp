"""Reception (front-desk) service for HotelOS — PostgreSQL backed.

Owns ``room_types``, ``rooms``, ``guests``, ``reservations`` and ``charges``.
Exposes REST endpoints for check-in/check-out and talks to the rest of the
system **only** through the broker (:mod:`common.broker_client`).

Two core algorithms live here:

* :meth:`ReceptionService.assign_room` — strict, ordered room selection.
* :meth:`ReceptionService.calculate_bill` — check-out billing with edge cases.

Concurrency (TS-06) is handled by the database: candidate rooms are locked with
``SELECT … FOR UPDATE`` inside the transaction, so two concurrent check-ins can
never grab the same room. Run it with::

    python -m services.reception     # broker + postgres must be running
"""

import datetime as dt
import uuid
from typing import List, Optional

import httpx
import uvicorn
from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.config import get_settings
from common.constants import (
    BIND_HOST,
    HOTEL_NAME,
    HOTEL_WIFI_PASSWORD,
    HOTEL_WIFI_SSID,
    MIN_NIGHTS,
    PROXIMITY_ELEVATOR,
    PROXIMITY_STAIRS,
    RESERVATION_SERVICE_PORT,
    ROOM_CLEAN,
    ROOM_DIRTY,
    ROOM_OCCUPIED,
    SERVICE_CHARGES,
    TOPIC_GUEST_CHECKED_IN,
    TOPIC_ORDER_CHARGED,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
)
from common.db_sync import SessionLocal
from common.errors import NotFoundError, RoomNotAvailableError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_guest_name, validate_room_no
from domain.models import Charge, Guest, Reservation, Room, RoomType

LOGGER = get_logger(__name__)

# A tz-aware minimum so rooms never cleaned sort as the longest-clean.
_MIN_DT = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
_IN_HOUSE = "in_house"
_CHECKED_OUT = "checked_out"


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _auth_headers(request):
    """Forward the receptionist's bearer token to the Auth service."""
    token = request.headers.get("authorization", "")
    return {"Authorization": token} if token else {}


def _provision_guest_account(request, full_name, room_no):
    """Ask Auth to create a temporary guest account; best-effort (returns None on failure)."""
    url = f"{get_settings().auth_internal_url}/auth/guest"
    try:
        with httpx.Client(timeout=8.0) as client:
            response = client.post(
                url, json={"full_name": full_name, "room_no": room_no}, headers=_auth_headers(request)
            )
        if response.status_code == 200:
            return response.json()
        LOGGER.warning("Guest provisioning failed (%s)", response.status_code)
    except httpx.HTTPError as error:
        LOGGER.warning("Guest provisioning call failed: %s", error)
    return None


def _deactivate_guest_account(request, user_id):
    """Ask Auth to deactivate a guest account at check-out (best-effort)."""
    url = f"{get_settings().auth_internal_url}/auth/guest/{user_id}/deactivate"
    try:
        with httpx.Client(timeout=8.0) as client:
            response = client.post(url, headers=_auth_headers(request))
        if response.status_code != 200:
            LOGGER.warning("Guest deactivation failed (%s)", response.status_code)
    except httpx.HTTPError as error:
        LOGGER.warning("Guest deactivation call failed: %s", error)


class CheckinRequest(BaseModel):
    """Incoming check-in payload from the front desk.

    Two modes: provide ``room_no`` to check a specific room in (manual override),
    or provide ``room_type`` (+ optional preferences) for an automatic best-room
    assignment. ``room_no`` takes precedence when both are present.
    """

    room_type: Optional[str] = None
    guest_name: str
    floor_pref: Optional[int] = None
    proximity_pref: Optional[str] = None
    quiet_pref: Optional[bool] = None
    room_no: Optional[int] = None


class CheckoutRequest(BaseModel):
    """Optional check-out body listing extra service charges to apply."""

    extras: List[str] = Field(default_factory=list)


class ReceptionService:
    """Implements room assignment and billing on top of PostgreSQL."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker and subscribe to the cross-service events."""
        self._broker.connect()
        self._broker.subscribe(TOPIC_ORDER_CHARGED, self._on_order_charged)
        self._broker.subscribe(TOPIC_ROOM_STATUS_CHANGED, self._on_status_changed)
        LOGGER.info("Reception service connected to broker")

    # -- A) room assignment -------------------------------------------------

    def assign_room(self, request):
        """Assign the best CLEAN room matching ``request`` and publish check-in.

        The candidate rooms are locked ``FOR UPDATE`` for the duration of the
        transaction; a concurrent check-in blocks on the same rows and re-reads
        after commit, so it can never select an already-taken room (TS-06).
        """
        guest_name = validate_guest_name(request.guest_name)
        with SessionLocal() as session:
            room_type = self._validate_room_type(session, request.room_type)
            candidates = session.scalars(
                select(Room)
                .where(Room.room_type_code == room_type, Room.status == ROOM_CLEAN)
                .with_for_update()
            ).all()
            if not candidates:
                raise RoomNotAvailableError(self._no_room_message(session, room_type))
            room = self._rank_rooms(
                candidates, request.floor_pref, request.proximity_pref, request.quiet_pref
            )[0]
            view, event = self._check_in(session, room, room_type, guest_name)
            session.commit()
        self._broker.publish(TOPIC_GUEST_CHECKED_IN, event)
        LOGGER.info("Checked in %s into room %s", view["guest_id"], view["room_no"])
        return view

    def assign_specific_room(self, room_no, guest_name):
        """Manual override: check a guest into an explicitly chosen room.

        The room row is locked ``FOR UPDATE`` (same guarantee as the automatic
        path), so two receptionists cannot both grab the same room.
        """
        guest_name = validate_guest_name(guest_name)
        with SessionLocal() as session:
            valid = set(session.scalars(select(Room.room_no)).all())
            room_no = validate_room_no(room_no, valid)
            room = session.scalars(
                select(Room).where(Room.room_no == room_no).with_for_update()
            ).one()
            if room.status != ROOM_CLEAN:
                raise RoomNotAvailableError(
                    f"Room {room_no} is not available (status: {room.status})."
                )
            view, event = self._check_in(session, room, room.room_type_code, guest_name)
            session.commit()
        self._broker.publish(TOPIC_GUEST_CHECKED_IN, event)
        LOGGER.info("Manually checked in %s into room %s", view["guest_id"], view["room_no"])
        return view

    def free_rooms(self, floor=None, near_elevator=None, quiet=None, room_type=None):
        """Return free (clean) rooms matching the filters, marking the best pick."""
        with SessionLocal() as session:
            query = select(Room).where(Room.status == ROOM_CLEAN)
            if floor is not None:
                query = query.where(Room.floor == floor)
            if near_elevator is not None:
                query = query.where(Room.near_elevator == near_elevator)
            if quiet is not None:
                query = query.where(Room.quiet_zone == quiet)
            if room_type is not None:
                query = query.where(Room.room_type_code == room_type)
            rooms = session.scalars(query).all()
            # Recommendation honours the active filters as soft preferences.
            ranked = self._rank_rooms(
                rooms,
                floor_pref=floor,
                proximity_pref=PROXIMITY_ELEVATOR if near_elevator else None,
                quiet_pref=quiet,
            )
            recommended = ranked[0].room_no if ranked else None
            views = [
                self._free_view(room, room.room_no == recommended)
                for room in sorted(rooms, key=lambda r: r.room_no)
            ]
            return {"rooms": views, "recommended_room_no": recommended}

    def _free_view(self, room, recommended):
        """Return one free room as a dict for the front-desk browser."""
        cleaned = room.last_cleaned_at.isoformat() if room.last_cleaned_at else None
        return {
            "room_no": room.room_no,
            "room_type": room.room_type_code,
            "floor": room.floor,
            "near_elevator": room.near_elevator,
            "quiet_zone": room.quiet_zone,
            "last_cleaned_at": cleaned,
            "recommended": recommended,
        }

    def _check_in(self, session, room, room_type, guest_name):
        """Create the guest + reservation, occupy the room; return (view, event)."""
        price = session.scalar(select(RoomType.base_price).where(RoomType.code == room_type))
        guest = Guest(full_name=guest_name)
        session.add(guest)
        session.flush()
        reservation = Reservation(
            guest_id=guest.id, room_no=room.room_no, nightly_rate=price, status=_IN_HOUSE
        )
        session.add(reservation)
        session.flush()
        room.status = ROOM_OCCUPIED
        view = {
            "room_no": room.room_no,
            "room_type": room_type,
            "floor": room.floor,
            "guest_id": str(guest.id),
            "reservation_id": str(reservation.id),
            "guest_name": guest_name,
            "check_in_date": reservation.check_in.isoformat(),
        }
        event = {
            "guest_id": str(guest.id),
            "room_no": room.room_no,
            "full_name": guest_name,
            "room_type": room_type,
            "check_in_date": reservation.check_in.isoformat(),
        }
        return view, event

    def _validate_room_type(self, session, value):
        """Return ``value`` if it is a known room type, else raise."""
        codes = set(session.scalars(select(RoomType.code)).all())
        if value not in codes:
            raise ValidationError(f"Unknown room type: {value!r}")
        return value

    def _rank_rooms(self, rooms, floor_pref=None, proximity_pref=None, quiet_pref=None):
        """Rank candidate rooms best-first by the front-desk selection algorithm.

        Order of preference: a quiet room when one is wanted, then the
        longest-since-cleaned room (freshness rotation), then the preferred
        proximity (elevator/stairs). A preferred floor isolates that floor first.
        """
        pool = self._apply_floor_pref(rooms, floor_pref)

        def key(room):
            quiet_rank = (0 if room.quiet_zone else 1) if quiet_pref else 0
            return (
                quiet_rank,
                room.last_cleaned_at or _MIN_DT,
                self._proximity_rank(room, proximity_pref),
            )

        return sorted(pool, key=key)

    def _apply_floor_pref(self, rooms, floor_pref):
        """Isolate the preferred floor, falling back to all rooms if none match."""
        if floor_pref is None:
            return rooms
        same_floor = [room for room in rooms if room.floor == floor_pref]
        return same_floor if same_floor else rooms

    def _proximity_rank(self, room, proximity_pref):
        """Step 6 tie-breaker: 0 for the preferred proximity, 1 otherwise."""
        if proximity_pref == PROXIMITY_ELEVATOR:
            return 0 if room.near_elevator else 1
        if proximity_pref == PROXIMITY_STAIRS:
            return 0 if not room.near_elevator else 1
        return 0

    def _no_room_message(self, session, room_type):
        """Build a safe RoomNotAvailableError message suggesting alternatives."""
        clean_types = set(
            session.scalars(
                select(Room.room_type_code).where(Room.status == ROOM_CLEAN).distinct()
            ).all()
        )
        alternatives = sorted(clean_types - {room_type})
        if alternatives:
            return (
                f"No clean '{room_type}' room available. "
                f"Alternatives: {', '.join(alternatives)}."
            )
        return f"No clean '{room_type}' room available; added to the waiting list."

    def attach_guest_account(self, reservation_id, user_id, login):
        """Link a freshly provisioned guest account to its reservation."""
        with SessionLocal() as session:
            reservation = session.get(Reservation, uuid.UUID(reservation_id))
            if reservation is not None:
                reservation.guest_user_id = user_id
                reservation.guest_login = login
                session.commit()

    def my_stay(self, user_id):
        """Return the caller guest's own active stay only (row-level scoping)."""
        if not user_id:
            raise NotFoundError("No active stay for this account.")
        with SessionLocal() as session:
            reservation = session.scalar(
                select(Reservation).where(
                    Reservation.guest_user_id == user_id, Reservation.status == _IN_HOUSE
                )
            )
            if reservation is None:
                raise NotFoundError("No active stay for this account.")
            room = session.get(Room, reservation.room_no)
            guest = session.get(Guest, reservation.guest_id)
            charges = session.scalars(
                select(Charge).where(Charge.reservation_id == reservation.id)
            ).all()
            return {
                "room_no": reservation.room_no,
                "room_type": room.room_type_code if room else None,
                "floor": room.floor if room else None,
                "status": room.status if room else None,
                "guest_name": guest.full_name if guest else None,
                "check_in": reservation.check_in.isoformat(),
                "nightly_rate": float(reservation.nightly_rate),
                "charges": [
                    {"amount": float(c.amount), "description": c.description} for c in charges
                ],
            }

    # -- B) billing ---------------------------------------------------------

    def calculate_bill(self, room_no, extras=None):
        """Compute the check-out bill for the guest in ``room_no`` and vacate it.

        Returns ``(bill, guest_user_id)`` so the caller can deactivate the
        temporary guest account after a successful check-out.
        """
        with SessionLocal() as session:
            room_no = validate_room_no(room_no, set(session.scalars(select(Room.room_no)).all()))
            reservation = session.scalar(
                select(Reservation)
                .where(Reservation.room_no == room_no, Reservation.status == _IN_HOUSE)
                .with_for_update()
            )
            if reservation is None:
                raise NotFoundError(f"No checked-in guest in room {room_no}.")
            charges = session.scalars(
                select(Charge).where(Charge.reservation_id == reservation.id)
            ).all()
            bill = self._compute_bill(reservation, charges, extras or [])
            reservation.status = _CHECKED_OUT
            reservation.check_out = _now()
            session.get(Room, room_no).status = ROOM_DIRTY  # now needs cleaning
            guest_id = str(reservation.guest_id)
            guest_user_id = reservation.guest_user_id
            session.commit()
        self._broker.publish(
            TOPIC_ROOM_VACATED, {"room_no": room_no, "guest_id": guest_id, "total": bill["total"]}
        )
        LOGGER.info("Checked out room %s, total %.2f", room_no, bill["total"])
        return bill, guest_user_id

    def _compute_bill(self, reservation, charges, extras):
        """Apply the billing algorithm and return a breakdown dict."""
        nights = max((_now() - reservation.check_in).days, MIN_NIGHTS)  # early checkout -> 1
        room_charge = float(reservation.nightly_rate) * nights
        service_total = sum(float(charge.amount) for charge in charges)
        extras_total = self._extras_total(extras)
        subtotal = room_charge + service_total + extras_total
        discount = float(reservation.discount_rate)
        total = max(subtotal * (1.0 - discount), 0.0)  # never bill a negative amount
        return {
            "guest_id": str(reservation.guest_id),
            "room_no": reservation.room_no,
            "nights": nights,
            "room_charge": room_charge,
            "service_total": service_total,
            "extras_total": extras_total,
            "subtotal": subtotal,
            "discount_rate": discount,
            "total": total,
        }

    def _extras_total(self, extras):
        """Sum known extra service charges, rejecting unknown ones."""
        total = 0.0
        for name in extras:
            if name not in SERVICE_CHARGES:
                raise ValidationError(f"Unknown extra charge: {name!r}")
            total += SERVICE_CHARGES[name]
        return total

    # -- C) event handlers --------------------------------------------------

    def _on_order_charged(self, topic, payload):
        """Post an incoming room-service charge to the room's active reservation."""
        if not isinstance(payload, dict) or "room_no" not in payload or "amount" not in payload:
            LOGGER.warning("Malformed order.charged payload: %r", payload)
            return
        room_no = payload["room_no"]
        with SessionLocal() as session:
            reservation = session.scalar(
                select(Reservation).where(
                    Reservation.room_no == room_no, Reservation.status == _IN_HOUSE
                )
            )
            if reservation is None:
                LOGGER.warning("order.charged for room %s with no active reservation", room_no)
                return
            description = payload.get("description") or payload.get("desc") or "room service order"
            session.add(
                Charge(
                    reservation_id=reservation.id, amount=payload["amount"], description=description
                )
            )
            session.commit()
        LOGGER.info("Charged %.2f to room %s", payload["amount"], room_no)

    def _on_status_changed(self, topic, payload):
        """Sync a room's status/last_cleaned_at when housekeeping reports a change."""
        if not isinstance(payload, dict) or "room_no" not in payload or "status" not in payload:
            LOGGER.warning("Malformed room.status_changed payload: %r", payload)
            return
        room_no = payload["room_no"]
        with SessionLocal() as session:
            room = session.get(Room, room_no)
            if room is None:
                LOGGER.warning("status_changed for unknown room %s", room_no)
                return
            room.status = payload["status"]
            self._apply_timestamp(room, payload.get("timestamp"))
            session.commit()
        LOGGER.info("Room %s status synced to %s", room_no, payload["status"])

    def _apply_timestamp(self, room, timestamp_iso):
        """Set last_cleaned_at from an ISO string (assume UTC if naive)."""
        if not timestamp_iso:
            return
        try:
            parsed = dt.datetime.fromisoformat(timestamp_iso)
        except (TypeError, ValueError) as error:
            LOGGER.warning("Bad timestamp %r: %s", timestamp_iso, error)
            return
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        room.last_cleaned_at = parsed

    # -- views --------------------------------------------------------------

    def rooms_snapshot(self):
        """Return a JSON-serializable snapshot of the current inventory."""
        with SessionLocal() as session:
            rooms = session.scalars(select(Room).order_by(Room.room_no)).all()
            occupants = {
                r.room_no: str(r.guest_id)
                for r in session.scalars(
                    select(Reservation).where(Reservation.status == _IN_HOUSE)
                ).all()
            }
            return [self._room_view(room, occupants.get(room.room_no)) for room in rooms]

    def guests_list(self):
        """Return a directory of guests with their current room (if checked in)."""
        with SessionLocal() as session:
            in_house = {
                r.guest_id: r.room_no
                for r in session.scalars(
                    select(Reservation).where(Reservation.status == _IN_HOUSE)
                ).all()
            }
            guests = session.scalars(select(Guest).order_by(Guest.created_at.desc())).all()
            return [
                {
                    "id": str(g.id),
                    "name": g.full_name,
                    "email": g.email,
                    "phone": g.phone,
                    "current_room": in_house.get(g.id),
                    "in_house": g.id in in_house,
                }
                for g in guests
            ]

    def reservations_list(self, limit=200):
        """Return recent bookings (guest, room, dates, status); no sensitive rates."""
        with SessionLocal() as session:
            rows = session.execute(
                select(
                    Reservation.id,
                    Guest.full_name,
                    Reservation.room_no,
                    Room.room_type_code,
                    Reservation.check_in,
                    Reservation.check_out,
                    Reservation.status,
                )
                .join(Guest, Guest.id == Reservation.guest_id)
                .join(Room, Room.room_no == Reservation.room_no)
                .order_by(Reservation.created_at.desc())
                .limit(limit)
            ).all()
            return [
                {
                    "id": str(rid),
                    "guest_name": name,
                    "room_no": room_no,
                    "room_type": room_type,
                    "check_in": check_in.isoformat() if check_in else None,
                    "check_out": check_out.isoformat() if check_out else None,
                    "status": status,
                }
                for rid, name, room_no, room_type, check_in, check_out, status in rows
            ]

    def _room_view(self, room, guest_id):
        """Return one room as a plain dict for REST responses."""
        cleaned = room.last_cleaned_at.isoformat() if room.last_cleaned_at else None
        return {
            "room_no": room.room_no,
            "room_type": room.room_type_code,
            "floor": room.floor,
            "near_elevator": room.near_elevator,
            "quiet_zone": room.quiet_zone,
            "status": room.status,
            "last_cleaned_at": cleaned,
            "guest_id": guest_id,
        }


# ---------------------------------------------------------------------------
# FastAPI layer (external actors). All input is validated; errors stay safe.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Reception Service")
service = ReceptionService()
install_exception_handlers(app)  # global safe error handling for every endpoint


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


def _build_receipt(view, account):
    """Assemble the printable check-in receipt (account may be None on failure)."""
    return {
        "hotel_name": HOTEL_NAME,
        "guest_name": view["guest_name"],
        "room_no": view["room_no"],
        "room_type": view["room_type"],
        "floor": view["floor"],
        "check_in": view["check_in_date"],
        "check_out": None,  # set on departure
        "login": account["login"] if account else None,
        "password": account["password"] if account else None,
        "wifi": {"ssid": HOTEL_WIFI_SSID, "password": HOTEL_WIFI_PASSWORD},
    }


@app.get("/rooms/free")
def free_rooms(
    floor: Optional[int] = None,
    near_elevator: Optional[bool] = None,
    quiet: Optional[bool] = None,
    room_type: Optional[str] = None,
    _=Depends(require_permission("frontdesk:view")),
):
    """List free rooms (filterable) with the system's recommended pick marked."""
    return {"ok": True, **service.free_rooms(floor, near_elevator, quiet, room_type)}


@app.post("/checkin")
def checkin(
    body: CheckinRequest,
    http_request: Request,
    _=Depends(require_permission("frontdesk:create")),
):
    """Assign a room (auto or manual), issue a guest account, and return a receipt."""
    if body.room_no is not None:
        view = service.assign_specific_room(body.room_no, body.guest_name)  # manual override
    elif body.room_type is not None:
        view = service.assign_room(body)  # automatic best-room recommendation
    else:
        raise ValidationError("Provide a room_type (automatic) or a room_no (manual).")
    account = _provision_guest_account(http_request, view["guest_name"], view["room_no"])
    if account is not None:
        service.attach_guest_account(view["reservation_id"], account["user_id"], account["login"])
    return {
        "ok": True,
        **view,
        "guest_login": account["login"] if account else None,
        "guest_password": account["password"] if account else None,  # shown once
        "receipt": _build_receipt(view, account),
    }


@app.post("/checkout/{room_no}")
def checkout(
    room_no: int,
    http_request: Request,
    body: Optional[CheckoutRequest] = None,
    _=Depends(require_permission("frontdesk:update")),
):
    """Compute the bill for ``room_no``, free the room, and block the guest account."""
    extras = body.extras if body else []
    bill, guest_user_id = service.calculate_bill(room_no, extras)
    if guest_user_id:
        _deactivate_guest_account(http_request, guest_user_id)
    return {"ok": True, "bill": bill, "guest_account_deactivated": bool(guest_user_id)}


@app.get("/me")
def my_stay(claims=Depends(require_permission("reservations:view"))):
    """Return the calling guest's own active stay only (their room)."""
    return {"ok": True, "stay": service.my_stay(claims.get("sub"))}


@app.get("/rooms")
def rooms(_=Depends(require_permission("frontdesk:view"))):
    """Return the current inventory snapshot."""
    return {"ok": True, "rooms": service.rooms_snapshot()}


@app.get("/guests")
def guests(_=Depends(require_permission("frontdesk:view"))):
    """Return the guest directory (name, contact, current room)."""
    return {"ok": True, "guests": service.guests_list()}


@app.get("/reservations")
def reservations(_=Depends(require_permission("frontdesk:view"))):
    """Return recent bookings."""
    return {"ok": True, "reservations": service.reservations_list()}


def main():
    """Run the reception service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=RESERVATION_SERVICE_PORT)


if __name__ == "__main__":
    main()
