"""Housekeeping service for HotelOS — PostgreSQL backed.

Owns ``housekeeping_tasks``. Listens for vacated rooms, creates a cleaning task
per room, and drives each room through a two-phase status transition
(CLEANING -> CLEAN). Every status change is published on the broker, where
Reception and the Dashboard consume it. Run it with::

    python -m services.housekeeping   # broker + postgres must be running
"""

import datetime as dt
import threading

import uvicorn
from fastapi import Depends, FastAPI
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    CLEAN_DURATION_SECONDS,
    HOUSEKEEPING_SERVICE_PORT,
    ROOM_CLEAN,
    ROOM_CLEANING,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
)
from common.db_sync import SessionLocal
from common.errors import ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no
from domain.models import HousekeepingTask
from domain.reference import room_numbers

LOGGER = get_logger(__name__)

_PENDING = "pending"
_IN_PROGRESS = "in_progress"
_DONE = "done"


class HousekeepingService:
    """Maintains cleaning tasks and emits room status events."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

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
        with SessionLocal() as session:
            pending = session.scalar(
                select(HousekeepingTask.id).where(
                    HousekeepingTask.room_no == room_no, HousekeepingTask.status == _PENDING
                )
            )
            if pending is None:
                session.add(HousekeepingTask(room_no=room_no, status=_PENDING))
                session.commit()
        LOGGER.info("Room %s queued for cleaning", room_no)

    def clean(self, room_no):
        """Start the two-phase clean of a queued room and return its number.

        Phase 1 marks the task in-progress and publishes CLEANING immediately;
        phase 2 publishes CLEAN with a timestamp after a short delay.
        """
        room_no = self._claim_task(room_no)
        self._publish_status(room_no, ROOM_CLEANING)  # phase 1
        timer = threading.Timer(CLEAN_DURATION_SECONDS, self._finish_cleaning, args=(room_no,))
        timer.daemon = True
        timer.start()
        return room_no

    def _claim_task(self, room_no):
        """Reject invalid/not-queued rooms; mark the pending task in-progress."""
        room_no = validate_room_no(room_no, room_numbers())
        with SessionLocal() as session:
            task = session.scalar(
                select(HousekeepingTask)
                .where(HousekeepingTask.room_no == room_no, HousekeepingTask.status == _PENDING)
                .with_for_update()
            )
            if task is None:
                raise ValidationError(f"Room {room_no} is not in the cleaning queue.")
            task.status = _IN_PROGRESS
            session.commit()
        return room_no

    def _finish_cleaning(self, room_no):
        """Phase 2: mark the task done and announce the room is CLEAN."""
        with SessionLocal() as session:
            task = session.scalar(
                select(HousekeepingTask)
                .where(HousekeepingTask.room_no == room_no, HousekeepingTask.status == _IN_PROGRESS)
                .with_for_update()
            )
            if task is not None:
                task.status = _DONE
                session.commit()
        timestamp = dt.datetime.now(dt.timezone.utc).isoformat()
        self._publish_status(room_no, ROOM_CLEAN, timestamp=timestamp)
        LOGGER.info("Room %s cleaned", room_no)

    def _publish_status(self, room_no, new_status, timestamp=None):
        """Publish a room.status_changed event for Reception/Dashboard."""
        payload = {"room_no": room_no, "status": new_status}
        if timestamp is not None:
            payload["timestamp"] = timestamp
        self._broker.publish(TOPIC_ROOM_STATUS_CHANGED, payload)
        LOGGER.info("Room %s -> %s", room_no, new_status)

    def queue_snapshot(self):
        """Return the room numbers awaiting cleaning (FIFO by creation time)."""
        with SessionLocal() as session:
            return list(
                session.scalars(
                    select(HousekeepingTask.room_no)
                    .where(HousekeepingTask.status == _PENDING)
                    .order_by(HousekeepingTask.created_at)
                ).all()
            )


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Housekeeping Service")
service = HousekeepingService()
install_exception_handlers(app)  # global safe error handling for every endpoint


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


@app.post("/clean/{room_no}")
def clean(room_no: int, _=Depends(require_permission("housekeeping:update"))):
    """Start cleaning a queued room (publishes CLEANING, then CLEAN)."""
    return {"ok": True, "room_no": service.clean(room_no), "status": ROOM_CLEANING}


@app.get("/queue")
def queue(_=Depends(require_permission("housekeeping:view"))):
    """Return the current cleaning queue."""
    return {"ok": True, "queue": service.queue_snapshot()}


def main():
    """Run the housekeeping service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=HOUSEKEEPING_SERVICE_PORT)


if __name__ == "__main__":
    main()
