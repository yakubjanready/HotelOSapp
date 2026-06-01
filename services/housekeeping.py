"""Housekeeping service for HotelOS.

Listens for vacated rooms, queues them for cleaning, and drives each room
through a two-phase status transition (CLEANING -> CLEAN). Every status change
is published on the broker, where Reception and the Dashboard consume it. The
service communicates **only** through :mod:`common.broker_client`.

The cleaning queue is a :class:`collections.deque`: rooms are cleaned in the
order they are vacated (FIFO), and a deque gives O(1) append/popleft at both
ends — the natural fit for a work queue. Run it with::

    python -m services.housekeeping   # the broker must already be running
"""

import threading
from collections import deque
from datetime import datetime

import uvicorn
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse

from common.broker_client import BrokerClient
from common.constants import (
    BROKER_HOST,
    CLEAN_DURATION_SECONDS,
    HOUSEKEEPING_SERVICE_PORT,
    ROOM_CLEAN,
    ROOM_CLEANING,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
)
from common.errors import HotelOSError, SAFE_GENERIC_MESSAGE, ValidationError
from common.logging_config import get_logger
from common.seed_data import build_rooms
from common.validation import validate_room_no

LOGGER = get_logger(__name__)

# HotelOS error -> HTTP status mapping for safe REST responses.
_ERROR_STATUS = {ValidationError: status.HTTP_400_BAD_REQUEST}


class HousekeepingService:
    """Maintains the cleaning queue and emits room status events."""

    def __init__(self, broker=None):
        # FIFO work queue of room numbers awaiting cleaning.
        self._queue = deque()
        self._lock = threading.Lock()
        self._broker = broker or BrokerClient()
        # Known room numbers (the building's rooms) used to validate input.
        self._known_rooms = {room.room_no for room in build_rooms()}

    def start(self):
        """Connect to the broker and subscribe to vacated-room events."""
        self._broker.connect()
        self._broker.subscribe(TOPIC_ROOM_VACATED, self._on_room_vacated)
        LOGGER.info("Housekeeping service connected to broker")

    def _on_room_vacated(self, topic, payload):
        """Queue a freshly vacated room for cleaning (ignores duplicates)."""
        if not isinstance(payload, dict) or "room_no" not in payload:
            LOGGER.warning("Malformed room.vacated payload: %r", payload)
            return
        room_no = payload["room_no"]
        with self._lock:
            if room_no not in self._queue:
                self._queue.append(room_no)
        LOGGER.info("Room %s queued for cleaning", room_no)

    def clean(self, room_no):
        """Start the two-phase clean of a queued room and return its number.

        Phase 1 publishes CLEANING immediately and removes the room from the
        queue; phase 2 publishes CLEAN (with a timestamp) after a short delay,
        simulating the time the cleaning takes.
        """
        room_no = self._validate_queued(room_no)
        self._publish_status(room_no, ROOM_CLEANING)  # phase 1
        timer = threading.Timer(CLEAN_DURATION_SECONDS, self._finish_cleaning, args=(room_no,))
        timer.daemon = True
        timer.start()
        return room_no

    def _validate_queued(self, room_no):
        """Reject invalid or not-queued room numbers; remove from the queue."""
        room_no = validate_room_no(room_no, self._known_rooms)  # ValidationError if bad
        with self._lock:
            if room_no not in self._queue:
                raise ValidationError(f"Room {room_no} is not in the cleaning queue.")
            self._queue.remove(room_no)
        return room_no

    def _finish_cleaning(self, room_no):
        """Phase 2: announce the room is CLEAN with the completion timestamp."""
        self._publish_status(room_no, ROOM_CLEAN, timestamp=datetime.now().isoformat())
        LOGGER.info("Room %s cleaned", room_no)

    def _publish_status(self, room_no, new_status, timestamp=None):
        """Publish a room.status_changed event for Reception/Dashboard."""
        payload = {"room_no": room_no, "status": new_status}
        if timestamp is not None:
            payload["timestamp"] = timestamp
        self._broker.publish(TOPIC_ROOM_STATUS_CHANGED, payload)
        LOGGER.info("Room %s -> %s", room_no, new_status)

    def queue_snapshot(self):
        """Return the current cleaning queue as a list (front first)."""
        with self._lock:
            return list(self._queue)


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Housekeeping Service")
service = HousekeepingService()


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
        LOGGER.exception("Unhandled error in housekeeping endpoint")
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            content={"ok": False, "error": SAFE_GENERIC_MESSAGE})


@app.post("/clean/{room_no}")
def clean(room_no: int):
    """Start cleaning a queued room (publishes CLEANING, then CLEAN)."""
    return _run(lambda: {"room_no": service.clean(room_no), "status": ROOM_CLEANING})


@app.get("/queue")
def queue():
    """Return the current cleaning queue."""
    return _run(lambda: {"queue": service.queue_snapshot()})


def main():
    """Run the housekeeping service with Uvicorn."""
    uvicorn.run(app, host=BROKER_HOST, port=HOUSEKEEPING_SERVICE_PORT)


if __name__ == "__main__":
    main()
