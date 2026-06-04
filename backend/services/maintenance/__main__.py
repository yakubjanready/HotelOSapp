"""Maintenance service for HotelOS — PostgreSQL backed.

Owns ``maintenance_requests`` and ``technicians``. Reported issues are dispatched
to technicians by urgency: the most urgent OPEN request is assigned to the first
free technician (Critical=1 … Low=4; equal urgency breaks by report time). On
resolve, the technician is freed and the next waiting issue is dispatched. Run::

    python -m services.maintenance   # broker + postgres must be running
"""

import uuid
from typing import Optional

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    MAINTENANCE_SERVICE_PORT,
    REQUEST_IN_PROGRESS,
    REQUEST_OPEN,
    REQUEST_RESOLVED,
    TOPIC_MAINTENANCE_ASSIGNED,
    TOPIC_MAINTENANCE_REPORTED,
    TOPIC_MAINTENANCE_RESOLVED,
    URGENCY_PRIORITY,
)
from common.db_sync import SessionLocal
from common.errors import NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no, validate_urgency
from domain.models import MaintenanceRequest, MediaAsset, Technician
from domain.reference import room_numbers

LOGGER = get_logger(__name__)


def issue_to_dict(request):
    """Render a MaintenanceRequest as a plain dict (with its numeric priority)."""
    return {
        "issue_id": str(request.id),
        "room_no": request.room_no,
        "urgency": request.urgency,
        "priority": URGENCY_PRIORITY[request.urgency],
        "status": request.status,
        "technician": request.technician_code,
    }


class ReportRequest(BaseModel):
    """Incoming maintenance report from an external actor (staff/guest)."""

    room_no: int
    urgency: str


class ResolveRequest(BaseModel):
    """Optional completion-photo media id supplied when a technician resolves."""

    photo_media_id: Optional[str] = None


class MaintenanceService:
    """Dispatches maintenance requests to technicians by urgency (DB backed)."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker (this service only publishes events)."""
        self._broker.connect()
        LOGGER.info("Maintenance service connected to broker")

    def report(self, room_no, urgency):
        """Validate and persist an issue; dispatch it now if a tech is free."""
        room_no = validate_room_no(room_no, room_numbers())
        urgency = validate_urgency(urgency)
        with SessionLocal() as session:
            request = MaintenanceRequest(room_no=room_no, urgency=urgency, status=REQUEST_OPEN)
            session.add(request)
            session.flush()
            assignment = self._dispatch(session)  # may assign this or a waiting issue
            issue = issue_to_dict(request)
            session.commit()
        self._broker.publish(
            TOPIC_MAINTENANCE_REPORTED,
            {
                "issue_id": issue["issue_id"],
                "room_no": room_no,
                "urgency": urgency,
                "priority": issue["priority"],
            },
        )
        if assignment is not None:
            self._publish_assigned(assignment)
        LOGGER.info("Reported %s (%s) for room %s", issue["issue_id"], urgency, room_no)
        return issue, assignment

    def resolve(self, issue_id, photo_media_id=None):
        """Resolve an assigned issue, free its tech, and dispatch the next one.

        An optional completion photo (media id) is validated against the media
        store and recorded as immutable proof of the repair.
        """
        with SessionLocal() as session:
            if photo_media_id and self._media_missing(session, photo_media_id):
                raise ValidationError("Completion photo not found; upload it first.")
            request = self._require_assigned(session, issue_id)
            technician = session.scalar(
                select(Technician)
                .where(Technician.code == request.technician_code)
                .with_for_update()
            )
            request.status = REQUEST_RESOLVED
            if photo_media_id:
                request.photo_media_id = photo_media_id
            if technician is not None:
                technician.is_available = True
            issue = issue_to_dict(request)
            assignment = self._dispatch(session)
            session.commit()
        self._broker.publish(
            TOPIC_MAINTENANCE_RESOLVED, {"issue_id": issue["issue_id"], "room_no": issue["room_no"]}
        )
        if assignment is not None:
            self._publish_assigned(assignment)
        LOGGER.info("Resolved %s", issue_id)
        return issue, assignment

    def _media_missing(self, session, photo_media_id):
        """Return whether the referenced photo does not exist (anti-forgery check)."""
        try:
            key = uuid.UUID(str(photo_media_id))
        except (ValueError, TypeError):
            return True
        return session.get(MediaAsset, key) is None

    def _dispatch(self, session):
        """Assign the most urgent OPEN issue to a free tech; return an assignment dict."""
        technician = session.scalar(
            select(Technician)
            .where(Technician.is_available.is_(True))
            .order_by(Technician.code)
            .with_for_update()
            .limit(1)
        )
        if technician is None:
            return None
        opens = session.scalars(
            select(MaintenanceRequest)
            .where(MaintenanceRequest.status == REQUEST_OPEN)
            .with_for_update()
        ).all()
        if not opens:
            return None
        request = min(opens, key=lambda r: (URGENCY_PRIORITY[r.urgency], r.reported_at))
        technician.is_available = False
        request.status = REQUEST_IN_PROGRESS
        request.technician_code = technician.code
        return {
            "issue_id": str(request.id),
            "room_no": request.room_no,
            "technician_id": technician.code,
            "technician_name": technician.name,
        }

    def _require_assigned(self, session, issue_id):
        """Return an open, currently-assigned issue (FOR UPDATE) or raise a safe error."""
        try:
            issue_uuid = uuid.UUID(str(issue_id))
        except (ValueError, TypeError):
            raise NotFoundError(f"No such open issue: {issue_id}")
        request = session.scalar(
            select(MaintenanceRequest).where(MaintenanceRequest.id == issue_uuid).with_for_update()
        )
        if request is None or request.status == REQUEST_RESOLVED:
            raise NotFoundError(f"No such open issue: {issue_id}")
        if request.status != REQUEST_IN_PROGRESS:
            raise ValidationError(f"Issue {issue_id} is not assigned to a technician.")
        return request

    def _publish_assigned(self, assignment):
        """Announce that an issue was assigned to a technician."""
        self._broker.publish(
            TOPIC_MAINTENANCE_ASSIGNED,
            {
                "issue_id": assignment["issue_id"],
                "room_no": assignment["room_no"],
                "technician_id": assignment["technician_id"],
                "technician_name": assignment["technician_name"],
            },
        )

    def issues_snapshot(self):
        """Return open issues, most urgent first (priority, then report time)."""
        with SessionLocal() as session:
            opens = session.scalars(
                select(MaintenanceRequest).where(MaintenanceRequest.status != REQUEST_RESOLVED)
            ).all()
            opens.sort(key=lambda r: (URGENCY_PRIORITY[r.urgency], r.reported_at))
            return [issue_to_dict(request) for request in opens]


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Maintenance Service")
service = MaintenanceService()
install_exception_handlers(app)  # global safe error handling for every endpoint


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


def _dispatch_view(issue, assignment):
    """Shape an (issue, optional assignment) pair into a REST response."""
    return {"issue": issue, "assignment": assignment}


@app.post("/report")
def report(request: ReportRequest, _=Depends(require_permission("maintenance:create"))):
    """Report a maintenance issue; assign a technician if one is free."""
    return {"ok": True, **_dispatch_view(*service.report(request.room_no, request.urgency))}


@app.post("/resolve/{issue_id}")
def resolve(
    issue_id: str,
    body: Optional[ResolveRequest] = None,
    _=Depends(require_permission("maintenance:update")),
):
    """Resolve an assigned issue (with an optional photo) and dispatch the next."""
    photo = body.photo_media_id if body else None
    return {"ok": True, **_dispatch_view(*service.resolve(issue_id, photo))}


@app.get("/issues")
def issues(_=Depends(require_permission("maintenance:view"))):
    """Return the open issues ordered by priority."""
    return {"ok": True, "issues": service.issues_snapshot()}


def main():
    """Run the maintenance service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=MAINTENANCE_SERVICE_PORT)


if __name__ == "__main__":
    main()
