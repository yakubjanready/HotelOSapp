"""Real-time operations dashboard for HotelOS.

A FastAPI app (port 8000) that subscribes to every operational event on the
broker, keeps a live in-memory view of rooms, orders, issues, and guests, and
pushes the updated view to connected browsers over WebSocket — no page reloads.

Security:

* A WebSocket connection must present a valid token (``?token=...``); without it
  the connection is rejected (:func:`common.security.require_token`).
* Every record sent to the browser is passed through
  :func:`common.security.to_public_view`, so sensitive fields (full billing,
  passport, full name) never leave the backend — guests appear by short name.
* Errors are handled safely; broker-callback failures never crash the service.

Run it (after the broker is up)::

    python -m dashboard.dashboard_service
"""

import asyncio
import threading
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from common.broker_client import BrokerClient
from common.constants import (
    BROKER_HOST,
    DASHBOARD_SERVICE_PORT,
    ORDER_DELIVERED,
    REQUEST_IN_PROGRESS,
    REQUEST_OPEN,
    ROOM_DIRTY,
    ROOM_OCCUPIED,
    TOPIC_GUEST_CHECKED_IN,
    TOPIC_MAINTENANCE_ASSIGNED,
    TOPIC_MAINTENANCE_REPORTED,
    TOPIC_MAINTENANCE_RESOLVED,
    TOPIC_ORDER_CREATED,
    TOPIC_ORDER_STATUS_CHANGED,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
)
from common.errors import AuthError
from common.logging_config import get_logger
from common.rest import install_exception_handlers
from common.seed_data import build_rooms
from common.security import require_token, to_public_view

LOGGER = get_logger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _seed_room_view(room):
    """Build a JSON-safe view dict for a seed room (initial dashboard state)."""
    cleaned = room.last_cleaned_at.isoformat() if room.last_cleaned_at else None
    return {
        "room_no": room.room_no,
        "room_type": room.room_type,
        "floor": room.floor,
        "near_elevator": room.near_elevator,
        "status": room.status,
        "last_cleaned_at": cleaned,
        "guest_id": room.current_guest_id,
    }


class DashboardState:
    """Thread-safe live view of rooms, orders, issues, and guests.

    Broker callbacks (background thread) mutate the state while the WebSocket
    layer (event loop) reads snapshots, so all access is guarded by a lock.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._rooms = {room.room_no: _seed_room_view(room) for room in build_rooms()}
        self._orders = {}  # order_id -> order view
        self._issues = {}  # issue_id -> issue view
        self._guests = {}  # room_no -> guest record (internal; holds full_name)
        self._handlers = {
            TOPIC_GUEST_CHECKED_IN: self._on_checked_in,
            TOPIC_ROOM_VACATED: self._on_vacated,
            TOPIC_ROOM_STATUS_CHANGED: self._on_room_status,
            TOPIC_ORDER_CREATED: self._on_order_created,
            TOPIC_ORDER_STATUS_CHANGED: self._on_order_status,
            TOPIC_MAINTENANCE_REPORTED: self._on_issue_reported,
            TOPIC_MAINTENANCE_ASSIGNED: self._on_issue_assigned,
            TOPIC_MAINTENANCE_RESOLVED: self._on_issue_resolved,
        }

    def topics(self):
        """Return all broker topics this state knows how to handle."""
        return tuple(self._handlers)

    def apply(self, topic, payload):
        """Route one event to its handler under the lock; ignore bad input."""
        if not isinstance(payload, dict):
            LOGGER.warning("Ignoring non-dict payload on %s", topic)
            return
        handler = self._handlers.get(topic)
        if handler is None:
            LOGGER.warning("No handler for topic %s", topic)
            return
        with self._lock:
            handler(payload)

    def public_snapshot(self):
        """Return a browser-safe snapshot; every record is minimized."""
        with self._lock:
            rooms = sorted(self._rooms.values(), key=lambda room: room["room_no"])
            issues = sorted(self._issues.values(), key=lambda issue: issue.get("priority", 99))
            return {
                "rooms": [to_public_view(room) for room in rooms],
                "orders": [to_public_view(order) for order in self._orders.values()],
                "issues": [to_public_view(issue) for issue in issues],
                "guests": [to_public_view(guest) for guest in self._guests.values()],
            }

    # -- event handlers (the lock is held by apply()) -----------------------

    def _on_checked_in(self, payload):
        """Record a new guest and mark their room occupied."""
        room_no = payload.get("room_no")
        self._guests[room_no] = {
            "guest_id": payload.get("guest_id"),
            "room_no": room_no,
            "full_name": payload.get("full_name"),
            "room_type": payload.get("room_type"),
        }
        room = self._rooms.get(room_no)
        if room is not None:
            room["status"] = ROOM_OCCUPIED
            room["guest_id"] = payload.get("guest_id")

    def _on_vacated(self, payload):
        """Drop the guest and mark their room dirty after checkout."""
        room_no = payload.get("room_no")
        self._guests.pop(room_no, None)
        room = self._rooms.get(room_no)
        if room is not None:
            room["status"] = ROOM_DIRTY
            room["guest_id"] = None

    def _on_room_status(self, payload):
        """Sync a room's status (and clean time) from a housekeeping event."""
        room = self._rooms.get(payload.get("room_no"))
        if room is None:
            return
        if payload.get("status"):
            room["status"] = payload["status"]
        if payload.get("timestamp"):
            room["last_cleaned_at"] = payload["timestamp"]

    def _on_order_created(self, payload):
        """Track a newly created room-service order."""
        self._orders[payload.get("order_id")] = {
            "order_id": payload.get("order_id"),
            "room_no": payload.get("room_no"),
            "items": payload.get("items", []),
            "status": payload.get("status"),
            "total": payload.get("total"),
        }

    def _on_order_status(self, payload):
        """Update an order's status; drop it once delivered (no longer active)."""
        order = self._orders.get(payload.get("order_id"))
        if order is None:
            return
        order["status"] = payload.get("status")
        if payload.get("status") == ORDER_DELIVERED:
            self._orders.pop(payload.get("order_id"), None)

    def _on_issue_reported(self, payload):
        """Track a newly reported maintenance issue."""
        self._issues[payload.get("issue_id")] = {
            "issue_id": payload.get("issue_id"),
            "room_no": payload.get("room_no"),
            "urgency": payload.get("urgency"),
            "priority": payload.get("priority"),
            "status": REQUEST_OPEN,
            "technician": None,
        }

    def _on_issue_assigned(self, payload):
        """Mark an issue assigned to a technician."""
        issue = self._issues.get(payload.get("issue_id"))
        if issue is not None:
            issue["status"] = REQUEST_IN_PROGRESS
            issue["technician"] = payload.get("technician_name")

    def _on_issue_resolved(self, payload):
        """Drop a resolved issue (no longer open)."""
        self._issues.pop(payload.get("issue_id"), None)


class ConnectionManager:
    """Tracks active WebSocket clients and broadcasts snapshots to them.

    All methods run on the asyncio event loop, so the connection set needs no
    extra locking.
    """

    def __init__(self):
        self._connections = set()

    async def connect(self, websocket):
        """Accept and register a WebSocket connection."""
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket):
        """Forget a WebSocket connection."""
        self._connections.discard(websocket)

    async def broadcast(self, message):
        """Send ``message`` to every client, dropping any that fail."""
        dead = []
        for websocket in list(self._connections):
            try:
                await websocket.send_json(message)
            except Exception:  # a broken client must not stop the broadcast
                dead.append(websocket)
        for websocket in dead:
            self._connections.discard(websocket)


class DashboardService:
    """Wires the broker subscriptions, live state, and WebSocket broadcasts."""

    def __init__(self, broker=None):
        self._state = DashboardState()
        self.manager = ConnectionManager()
        self._broker = broker or BrokerClient()
        self._loop = None  # asyncio loop captured at startup

    def set_loop(self, loop):
        """Remember the running event loop so callbacks can schedule sends."""
        self._loop = loop

    def start(self):
        """Connect to the broker and subscribe to every dashboard topic."""
        self._broker.connect()
        for topic in self._state.topics():
            self._broker.subscribe(topic, self._on_event)
        LOGGER.info("Dashboard subscribed to %d topics", len(self._state.topics()))

    def snapshot(self):
        """Return the current browser-safe state snapshot."""
        return self._state.public_snapshot()

    def _on_event(self, topic, payload):
        """Broker callback: update state, then broadcast the new snapshot."""
        try:
            self._state.apply(topic, payload)
        except Exception:  # never let a bad event crash the listener thread
            LOGGER.exception("Failed to apply event on %s", topic)
            return
        self._broadcast()

    def _broadcast(self):
        """Schedule a broadcast on the event loop from the broker thread."""
        if self._loop is None:
            return
        snapshot = self._state.public_snapshot()
        asyncio.run_coroutine_threadsafe(self.manager.broadcast(snapshot), self._loop)


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Dashboard")
dashboard = DashboardService()
install_exception_handlers(app)  # global safe error handling for HTTP endpoints


@app.on_event("startup")
async def _startup():
    """Capture the event loop and connect the dashboard to the broker."""
    dashboard.set_loop(asyncio.get_running_loop())
    dashboard.start()


@app.get("/")
def index():
    """Serve the dashboard page (the token is entered there, not required here)."""
    return FileResponse(STATIC_DIR / "index.html")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Stream live snapshots to an authenticated browser; reject bad tokens."""
    token = websocket.query_params.get("token", "")
    try:
        require_token(token)
    except AuthError:
        LOGGER.warning("Rejected WebSocket connection: invalid token")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await dashboard.manager.connect(websocket)
    try:
        await websocket.send_json(dashboard.snapshot())  # initial state
        while True:
            await websocket.receive_text()  # keep the connection open
    except WebSocketDisconnect:
        dashboard.manager.disconnect(websocket)
    except Exception:  # any other failure: log and drop the client safely
        LOGGER.exception("WebSocket client error")
        dashboard.manager.disconnect(websocket)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def main():
    """Run the dashboard with Uvicorn."""
    uvicorn.run(app, host=BROKER_HOST, port=DASHBOARD_SERVICE_PORT)


if __name__ == "__main__":
    main()
