"""Reception (front-desk) service for HotelOS.

This service owns the room inventory and the guest records. It exposes REST
endpoints for check-in/check-out and talks to the rest of the system **only**
through the broker (:mod:`common.broker_client`).

Two core algorithms live here:

* :meth:`ReceptionService.assign_room` — strict, ordered room selection.
* :meth:`ReceptionService.calculate_bill` — check-out billing with edge cases.

A single :class:`threading.Lock` guards the inventory and guest map so two
concurrent check-ins can never grab the same room (TS-06). Run it with::

    python -m services.reception     # the broker must already be running
"""

import threading
from datetime import datetime
from typing import List, Optional

import uvicorn
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from common.broker_client import BrokerClient
from common.constants import (
    BROKER_HOST,
    GUEST_ID_PREFIX,
    MIN_NIGHTS,
    PROXIMITY_ELEVATOR,
    PROXIMITY_STAIRS,
    RESERVATION_SERVICE_PORT,
    ROOM_CLEAN,
    ROOM_PRICES,
    ROOM_TYPES,
    SERVICE_CHARGES,
    TOPIC_GUEST_CHECKED_IN,
    TOPIC_ORDER_CHARGED,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
)
from common.errors import (
    HotelOSError,
    NotFoundError,
    RoomNotAvailableError,
    SAFE_GENERIC_MESSAGE,
    ValidationError,
)
from common.logging_config import get_logger
from common.models import Guest
from common.seed_data import build_rooms
from common.validation import validate_guest_name, validate_room_no, validate_room_type

LOGGER = get_logger(__name__)

# HotelOS error -> HTTP status mapping for safe REST responses.
_ERROR_STATUS = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    RoomNotAvailableError: status.HTTP_409_CONFLICT,
    NotFoundError: status.HTTP_404_NOT_FOUND,
}


class CheckinRequest(BaseModel):
    """Incoming check-in payload from an external actor (front desk UI)."""

    room_type: str
    guest_name: str
    floor_pref: Optional[int] = None
    proximity_pref: Optional[str] = None


class CheckoutRequest(BaseModel):
    """Optional check-out body listing extra service charges to apply."""

    extras: List[str] = Field(default_factory=list)


class ReceptionService:
    """Owns the inventory + guests and implements assignment/billing."""

    def __init__(self, broker=None):
        self._inventory = build_rooms()
        self._inventory_by_no = {room.room_no: room for room in self._inventory}
        self._guests = {}  # room_no -> Guest
        self._guest_seq = 0
        self._lock = threading.Lock()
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

        Criteria are applied strictly in order (sequential filter + sort). The
        whole selection runs under the lock so concurrent check-ins are safe.
        """
        guest_name = validate_guest_name(request.guest_name)
        room_type = validate_room_type(request.room_type)
        with self._lock:
            candidates = self._candidates_for(room_type)  # steps 1-2
            if not candidates:
                raise RoomNotAvailableError(self._no_room_message(room_type))  # step 3
            ranked = self._rank_candidates(candidates, request)  # steps 4-6
            room = ranked[0]  # step 7: take the best candidate
            guest = self._register_guest(guest_name, room)
            room.mark_occupied(guest.guest_id)  # update inventory state
        self._publish_checked_in(guest, room)
        LOGGER.info("Checked in %s into room %s", guest.guest_id, room.room_no)
        return room

    def _candidates_for(self, room_type):
        """Steps 1-2: keep rooms of the requested type that are currently CLEAN."""
        by_type = [room for room in self._inventory if room.room_type == room_type]  # step 1
        return [room for room in by_type if room.status == ROOM_CLEAN]  # step 2

    def _rank_candidates(self, candidates, request):
        """Steps 4-6: longest-clean first, restricted to the preferred floor when
        possible, with elevator/stairs proximity as the final tie-breaker."""
        # Step 5: secondary filter on floor preference (keep all if none match).
        pool = self._apply_floor_pref(candidates, request.floor_pref)
        # Steps 4 & 6: primary sort = longest since cleaned; tie-break = proximity.
        return sorted(pool, key=lambda room: self._rank_key(room, request.proximity_pref))

    def _apply_floor_pref(self, rooms, floor_pref):
        """Step 5: isolate the preferred floor, falling back to all rooms."""
        if floor_pref is None:
            return rooms
        same_floor = [room for room in rooms if room.floor == floor_pref]
        return same_floor if same_floor else rooms

    def _rank_key(self, room, proximity_pref):
        """Sort key: (oldest last_cleaned first, then proximity rank)."""
        # A never-recorded clean time counts as the longest clean (datetime.min).
        return (room.last_cleaned_at or datetime.min,
                self._proximity_rank(room, proximity_pref))

    def _proximity_rank(self, room, proximity_pref):
        """Step 6 tie-breaker: 0 for the preferred proximity, 1 otherwise."""
        if proximity_pref == PROXIMITY_ELEVATOR:
            return 0 if room.near_elevator else 1
        if proximity_pref == PROXIMITY_STAIRS:
            return 0 if not room.near_elevator else 1
        return 0  # no preference -> proximity does not affect ordering

    def _register_guest(self, guest_name, room):
        """Create and store a Guest for a freshly assigned room (holds the lock)."""
        self._guest_seq += 1
        guest = Guest(guest_id=f"{GUEST_ID_PREFIX}{self._guest_seq}", full_name=guest_name,
                      room_no=room.room_no, check_in_date=datetime.now(),
                      nightly_rate=ROOM_PRICES[room.room_type])
        self._guests[room.room_no] = guest
        return guest

    def _no_room_message(self, room_type):
        """Build a safe RoomNotAvailableError message suggesting alternatives."""
        alternatives = [other for other in ROOM_TYPES
                        if other != room_type and self._has_clean(other)]
        if alternatives:
            return (f"No clean '{room_type}' room available. "
                    f"Alternatives: {', '.join(alternatives)}.")
        return f"No clean '{room_type}' room available; added to the waiting list."

    def _has_clean(self, room_type):
        """Return True if at least one CLEAN room of ``room_type`` exists."""
        return any(room.room_type == room_type and room.status == ROOM_CLEAN
                   for room in self._inventory)

    # -- B) billing ---------------------------------------------------------

    def calculate_bill(self, room_no, extras=None):
        """Compute the check-out bill for the guest in ``room_no`` and vacate it."""
        room_no = validate_room_no(room_no, self._inventory_by_no)
        with self._lock:
            guest = self._guests.get(room_no)
            if guest is None:
                raise NotFoundError(f"No checked-in guest in room {room_no}.")
            bill = self._compute_bill(guest, extras or [])
            room = self._inventory_by_no[room_no]
            room.mark_dirty()  # checkout: the room now needs cleaning
            del self._guests[room_no]
        self._publish_vacated(room, guest, bill)
        LOGGER.info("Checked out room %s, total %.2f", room_no, bill["total"])
        return bill

    def _compute_bill(self, guest, extras):
        """Apply the billing algorithm and return a breakdown dict."""
        nights = self._nights_stayed(guest)  # early checkout still bills >= 1 night
        room_charge = guest.nightly_rate * nights
        service_total = sum(charge["amount"] for charge in guest.service_charges)
        extras_total = self._extras_total(extras)  # minibar, late checkout, ...
        subtotal = room_charge + service_total + extras_total
        total = subtotal * (1.0 - guest.discount_rate)  # apply discount
        total = max(total, 0.0)  # never bill a negative amount
        return {"guest_id": guest.guest_id, "room_no": guest.room_no, "nights": nights,
                "room_charge": room_charge, "service_total": service_total,
                "extras_total": extras_total, "subtotal": subtotal,
                "discount_rate": guest.discount_rate, "total": total}

    def _nights_stayed(self, guest):
        """Return nights stayed, clamped to MIN_NIGHTS for early checkouts."""
        nights = (datetime.now() - guest.check_in_date).days
        return max(nights, MIN_NIGHTS)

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
        """Add an incoming room-service order charge to the matching guest."""
        if not isinstance(payload, dict) or "room_no" not in payload or "amount" not in payload:
            LOGGER.warning("Malformed order.charged payload: %r", payload)
            return
        room_no = payload["room_no"]
        with self._lock:
            guest = self._guests.get(room_no)
            if guest is None:
                LOGGER.warning("order.charged for room %s with no guest", room_no)
                return
            description = payload.get("description") or payload.get("desc") or "room service order"
            guest.add_charge(payload["amount"], description)
        LOGGER.info("Charged %.2f to room %s", payload["amount"], room_no)

    def _on_status_changed(self, topic, payload):
        """Sync a room's status/last_cleaned_at when housekeeping reports a change."""
        if not isinstance(payload, dict) or "room_no" not in payload or "status" not in payload:
            LOGGER.warning("Malformed room.status_changed payload: %r", payload)
            return
        room_no = payload["room_no"]
        with self._lock:
            room = self._inventory_by_no.get(room_no)
            if room is None:
                LOGGER.warning("status_changed for unknown room %s", room_no)
                return
            self._apply_status(room, payload["status"], payload.get("timestamp"))
        LOGGER.info("Room %s status synced to %s", room_no, payload["status"])

    def _apply_status(self, room, new_status, timestamp_iso):
        """Update a room's status and optional last_cleaned_at (ISO string)."""
        room.status = new_status  # validated by the Room setter
        if timestamp_iso:
            try:
                room.last_cleaned_at = datetime.fromisoformat(timestamp_iso)
            except (TypeError, ValueError) as error:
                LOGGER.warning("Bad timestamp %r: %s", timestamp_iso, error)

    # -- publishing & views -------------------------------------------------

    def _publish_checked_in(self, guest, room):
        """Announce a completed check-in on the broker."""
        self._broker.publish(TOPIC_GUEST_CHECKED_IN, {
            "guest_id": guest.guest_id, "room_no": room.room_no, "full_name": guest.full_name,
            "room_type": room.room_type, "check_in_date": guest.check_in_date.isoformat()})

    def _publish_vacated(self, room, guest, bill):
        """Announce a checkout (room now free) on the broker."""
        self._broker.publish(TOPIC_ROOM_VACATED, {
            "room_no": room.room_no, "guest_id": guest.guest_id, "total": bill["total"]})

    def rooms_snapshot(self):
        """Return a JSON-serializable snapshot of the current inventory."""
        with self._lock:
            return [self._room_view(room) for room in self._inventory]

    def _room_view(self, room):
        """Return one room as a plain dict for REST responses."""
        cleaned = room.last_cleaned_at.isoformat() if room.last_cleaned_at else None
        return {"room_no": room.room_no, "room_type": room.room_type, "floor": room.floor,
                "near_elevator": room.near_elevator, "status": room.status,
                "last_cleaned_at": cleaned, "guest_id": room.current_guest_id}


# ---------------------------------------------------------------------------
# FastAPI layer (external actors). All input is validated; errors stay safe.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Reception Service")
service = ReceptionService()


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


def _error_response(error):
    """Map a HotelOSError to a safe JSON response (no stack trace leaks)."""
    code = _ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST)
    return JSONResponse(status_code=code, content={"ok": False, "error": str(error)})


def _run(thunk):
    """Run ``thunk``; convert known/unknown errors into safe responses."""
    try:
        return {"ok": True, **thunk()}
    except HotelOSError as error:
        return _error_response(error)
    except Exception:  # last-resort guard: never leak a traceback to the client
        LOGGER.exception("Unhandled error in reception endpoint")
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            content={"ok": False, "error": SAFE_GENERIC_MESSAGE})


@app.post("/checkin")
def checkin(request: CheckinRequest):
    """Validate the request, assign a room, and return the assignment."""
    return _run(lambda: _assignment_view(service.assign_room(request)))


@app.post("/checkout/{room_no}")
def checkout(room_no: int, request: Optional[CheckoutRequest] = None):
    """Compute and return the bill for ``room_no``, then free the room."""
    extras = request.extras if request else []
    return _run(lambda: {"bill": service.calculate_bill(room_no, extras)})


@app.get("/rooms")
def rooms():
    """Return the current inventory snapshot."""
    return _run(lambda: {"rooms": service.rooms_snapshot()})


def _assignment_view(room):
    """Shape an assigned Room into the check-in REST response."""
    return {"room_no": room.room_no, "room_type": room.room_type,
            "floor": room.floor, "guest_id": room.current_guest_id}


def main():
    """Run the reception service with Uvicorn."""
    uvicorn.run(app, host=BROKER_HOST, port=RESERVATION_SERVICE_PORT)


if __name__ == "__main__":
    main()
