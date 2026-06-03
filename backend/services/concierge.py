"""Concierge service for HotelOS — PostgreSQL backed.

Owns ``concierge_requests``. Guests/staff raise service requests (spa,
restaurant, transport, wake-up, …) which move through requested -> in_progress
-> done. Publishes concierge events for the dashboard and notifications worker.
Run it with::

    python -m services.concierge   # broker + postgres must be running
"""

import uuid

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    CONCIERGE_KINDS,
    CONCIERGE_SERVICE_PORT,
    CONCIERGE_STATES,
    TOPIC_CONCIERGE_REQUESTED,
    TOPIC_CONCIERGE_UPDATED,
)
from common.db_sync import SessionLocal
from common.errors import NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no
from domain.models import ConciergeRequest
from domain.reference import room_numbers

LOGGER = get_logger(__name__)
_DONE = CONCIERGE_STATES[-1]


def to_dict(request):
    """Render a ConciergeRequest as a plain dict."""
    return {
        "request_id": str(request.id),
        "room_no": request.room_no,
        "kind": request.kind,
        "details": request.details,
        "status": request.status,
    }


class RequestIn(BaseModel):
    """Incoming concierge request."""

    room_no: int
    kind: str
    details: str = ""


class ConciergeService:
    """Manages the concierge request lifecycle on PostgreSQL."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker (this service publishes concierge events)."""
        self._broker.connect()
        LOGGER.info("Concierge service connected to broker")

    def create(self, room_no, kind, details):
        """Validate and create a new request; publish concierge.requested."""
        room_no = validate_room_no(room_no, room_numbers())
        if kind not in CONCIERGE_KINDS:
            raise ValidationError(f"Unknown request kind: {kind!r}")
        with SessionLocal() as session:
            request = ConciergeRequest(
                room_no=room_no,
                kind=kind,
                details=(details or "")[:280],
                status=CONCIERGE_STATES[0],
            )
            session.add(request)
            session.flush()
            view = to_dict(request)
            session.commit()
        self._broker.publish(TOPIC_CONCIERGE_REQUESTED, view)
        LOGGER.info("Concierge request %s (%s) for room %s", view["request_id"], kind, room_no)
        return view

    def advance(self, request_id):
        """Advance a request to its next status; publish concierge.updated."""
        with SessionLocal() as session:
            request = self._get(session, request_id)
            next_status = self._next(request.status)
            if next_status is None:
                raise ValidationError(f"Request {request_id} is already '{request.status}'.")
            request.status = next_status
            view = to_dict(request)
            session.commit()
        self._broker.publish(TOPIC_CONCIERGE_UPDATED, view)
        LOGGER.info("Concierge request %s -> %s", request_id, next_status)
        return view

    def open_requests(self):
        """Return requests not yet done (oldest first)."""
        with SessionLocal() as session:
            rows = session.scalars(
                select(ConciergeRequest)
                .where(ConciergeRequest.status != _DONE)
                .order_by(ConciergeRequest.created_at)
            ).all()
            return [to_dict(request) for request in rows]

    def _get(self, session, request_id):
        try:
            request_uuid = uuid.UUID(str(request_id))
        except (ValueError, TypeError):
            raise NotFoundError(f"No such request: {request_id}")
        request = session.scalar(
            select(ConciergeRequest).where(ConciergeRequest.id == request_uuid).with_for_update()
        )
        if request is None:
            raise NotFoundError(f"No such request: {request_id}")
        return request

    def _next(self, current):
        if current not in CONCIERGE_STATES:
            return None
        index = CONCIERGE_STATES.index(current)
        return CONCIERGE_STATES[index + 1] if index + 1 < len(CONCIERGE_STATES) else None


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Concierge Service")
service = ConciergeService()
install_exception_handlers(app)


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


@app.post("/request")
def create(body: RequestIn, _=Depends(require_permission("concierge:create"))):
    """Raise a new concierge request."""
    return {"ok": True, "request": service.create(body.room_no, body.kind, body.details)}


@app.post("/request/{request_id}/advance")
def advance(request_id: str, _=Depends(require_permission("concierge:update"))):
    """Advance a request to its next status."""
    return {"ok": True, "request": service.advance(request_id)}


@app.get("/requests")
def requests(_=Depends(require_permission("concierge:view"))):
    """Return the open concierge requests."""
    return {"ok": True, "requests": service.open_requests()}


def main():
    """Run the concierge service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=CONCIERGE_SERVICE_PORT)


if __name__ == "__main__":
    main()
