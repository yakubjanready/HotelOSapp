"""Maintenance service for HotelOS.

Reported issues are dispatched to technicians by urgency. The open issues are
held in a :mod:`heapq` **min-heap** keyed first by urgency priority (Critical=1
… Low=4), so the most urgent issue is always popped first in O(log n). Heap
elements are tuples ``(priority_number, seq, request)``:

* ``priority_number`` — from :data:`URGENCY_PRIORITY`; lower means more urgent.
* ``seq`` — a monotonically increasing arrival counter. It serves as the FIFO
  tie-break (equal-priority issues come out oldest-first) **and** guarantees the
  third element (the non-orderable ``MaintenanceRequest``) is never compared.

The service communicates **only** through :mod:`common.broker_client`. Run it::

    python -m services.maintenance   # the broker must already be running
"""

import heapq
import threading

import uvicorn
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from common.broker_client import BrokerClient
from common.constants import (
    BROKER_HOST,
    ISSUE_ID_PREFIX,
    MAINTENANCE_SERVICE_PORT,
    REQUEST_IN_PROGRESS,
    REQUEST_OPEN,
    REQUEST_RESOLVED,
    TOPIC_MAINTENANCE_ASSIGNED,
    TOPIC_MAINTENANCE_REPORTED,
    TOPIC_MAINTENANCE_RESOLVED,
    URGENCY_PRIORITY,
)
from common.errors import (
    HotelOSError,
    NotFoundError,
    SAFE_GENERIC_MESSAGE,
    ValidationError,
)
from common.logging_config import get_logger
from common.models import MaintenanceRequest
from common.seed_data import build_rooms, build_technicians
from common.validation import validate_room_no, validate_urgency

LOGGER = get_logger(__name__)

# HotelOS error -> HTTP status mapping for safe REST responses.
_ERROR_STATUS = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    NotFoundError: status.HTTP_404_NOT_FOUND,
}


class ReportRequest(BaseModel):
    """Incoming maintenance report from an external actor (staff/guest)."""

    room_no: int
    urgency: str


def issue_to_dict(request):
    """Render a MaintenanceRequest as a plain dict (with its numeric priority)."""
    return {"issue_id": request.issue_id, "room_no": request.room_no,
            "urgency": request.urgency, "priority": URGENCY_PRIORITY[request.urgency],
            "status": request.status, "technician": request.technician}


class MaintenanceService:
    """Owns the priority queue + technicians and dispatches by urgency."""

    def __init__(self, broker=None):
        self._heap = []  # min-heap of (priority_number, seq, request)
        self._seq = 0  # monotonic arrival counter -> FIFO tie-break
        self._issue_seq = 0  # issue id counter
        self._open = {}  # issue_id -> MaintenanceRequest (not yet resolved)
        self._technicians = build_technicians()
        self._lock = threading.Lock()
        self._broker = broker or BrokerClient()
        self._known_rooms = {room.room_no for room in build_rooms()}

    def start(self):
        """Connect to the broker (this service only publishes events)."""
        self._broker.connect()
        LOGGER.info("Maintenance service connected to broker")

    def report(self, room_no, urgency):
        """Validate and enqueue an issue; dispatch it now if a tech is free."""
        room_no = validate_room_no(room_no, self._known_rooms)
        urgency = validate_urgency(urgency)
        with self._lock:
            request = self._create_request(room_no, urgency)
            self._push(request)
            assignment = self._try_dispatch()  # assign immediately if possible
        self._publish_reported(request)
        if assignment is not None:
            self._publish_assigned(*assignment)
        LOGGER.info("Reported %s (%s) for room %s", request.issue_id, urgency, room_no)
        return request, assignment

    def resolve(self, issue_id):
        """Resolve an assigned issue, free its tech, and dispatch the next one."""
        with self._lock:
            request = self._require_assigned(issue_id)
            technician = self._technician_by_id(request.technician)
            request.status = REQUEST_RESOLVED
            del self._open[issue_id]
            if technician is not None:
                technician.is_available = True
            assignment = self._try_dispatch()  # hand the next waiting issue over
        self._publish_resolved(request)
        if assignment is not None:
            self._publish_assigned(*assignment)
        LOGGER.info("Resolved %s", issue_id)
        return request, assignment

    def issues_snapshot(self):
        """Return open issues, most urgent first (priority, then arrival time)."""
        with self._lock:
            ordered = sorted(self._open.values(),
                             key=lambda req: (URGENCY_PRIORITY[req.urgency], req.reported_at))
            return [issue_to_dict(req) for req in ordered]

    # -- internal helpers (all assume the lock is held) ---------------------

    def _create_request(self, room_no, urgency):
        """Create an OPEN MaintenanceRequest and track it in the open map."""
        self._issue_seq += 1
        request = MaintenanceRequest(issue_id=f"{ISSUE_ID_PREFIX}{self._issue_seq}",
                                     room_no=room_no, urgency=urgency, status=REQUEST_OPEN)
        self._open[request.issue_id] = request
        return request

    def _push(self, request):
        """Push a request onto the heap with its priority and arrival counter."""
        self._seq += 1
        heapq.heappush(self._heap, (URGENCY_PRIORITY[request.urgency], self._seq, request))

    def _try_dispatch(self):
        """Pop the most urgent waiting issue to a free tech, or return None."""
        technician = self._free_technician()
        if technician is None or not self._heap:
            return None
        _, _, request = heapq.heappop(self._heap)
        technician.is_available = False
        request.status = REQUEST_IN_PROGRESS
        request.technician = technician.staff_id
        return request, technician

    def _free_technician(self):
        """Return the first available technician, or None if all are busy."""
        return next((tech for tech in self._technicians if tech.is_available), None)

    def _technician_by_id(self, technician_id):
        """Look up a technician by id, or None if not found."""
        return next((tech for tech in self._technicians
                     if tech.staff_id == technician_id), None)

    def _require_assigned(self, issue_id):
        """Return an open, currently-assigned issue or raise a safe error."""
        request = self._open.get(issue_id)
        if request is None:
            raise NotFoundError(f"No such open issue: {issue_id}")
        if request.status != REQUEST_IN_PROGRESS:
            raise ValidationError(f"Issue {issue_id} is not assigned to a technician.")
        return request

    # -- publishing ---------------------------------------------------------

    def _publish_reported(self, request):
        """Announce a newly reported issue on the broker."""
        self._broker.publish(TOPIC_MAINTENANCE_REPORTED, {
            "issue_id": request.issue_id, "room_no": request.room_no,
            "urgency": request.urgency, "priority": URGENCY_PRIORITY[request.urgency]})

    def _publish_assigned(self, request, technician):
        """Announce that an issue was assigned to a technician."""
        self._broker.publish(TOPIC_MAINTENANCE_ASSIGNED, {
            "issue_id": request.issue_id, "room_no": request.room_no,
            "technician_id": technician.staff_id, "technician_name": technician.name})

    def _publish_resolved(self, request):
        """Announce that an issue was resolved."""
        self._broker.publish(TOPIC_MAINTENANCE_RESOLVED, {
            "issue_id": request.issue_id, "room_no": request.room_no})


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Maintenance Service")
service = MaintenanceService()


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
        LOGGER.exception("Unhandled error in maintenance endpoint")
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            content={"ok": False, "error": SAFE_GENERIC_MESSAGE})


@app.post("/report")
def report(request: ReportRequest):
    """Report a maintenance issue; assign a technician if one is free."""
    return _run(lambda: _dispatch_view(*service.report(request.room_no, request.urgency)))


@app.post("/resolve/{issue_id}")
def resolve(issue_id: str):
    """Resolve an assigned issue and dispatch the next waiting one."""
    return _run(lambda: _dispatch_view(*service.resolve(issue_id)))


@app.get("/issues")
def issues():
    """Return the open issues ordered by priority."""
    return _run(lambda: {"issues": service.issues_snapshot()})


def _dispatch_view(request, assignment):
    """Shape an (issue, optional assignment) pair into a REST response.

    ``assignment`` describes whichever issue was just handed to a technician —
    the reported issue itself (for /report) or the next waiting one (for
    /resolve) — hence it carries its own issue id to stay unambiguous.
    """
    view = {"issue": issue_to_dict(request), "assignment": None}
    if assignment is not None:
        next_request, technician = assignment
        view["assignment"] = {"issue_id": next_request.issue_id,
                              "technician_id": technician.staff_id,
                              "technician_name": technician.name}
    return view


def main():
    """Run the maintenance service with Uvicorn."""
    uvicorn.run(app, host=BROKER_HOST, port=MAINTENANCE_SERVICE_PORT)


if __name__ == "__main__":
    main()
