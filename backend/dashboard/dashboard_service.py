"""Real-time operations dashboard for HotelOS.

A FastAPI app (port 8000) that subscribes to every operational event on the
broker, keeps a live in-memory view of rooms, orders, issues, and guests, and
pushes the updated view to connected browsers over WebSocket — no page reloads.

Each WebSocket message is an envelope ``{"type": "snapshot"|"update", "state":
{...}}``: a full ``snapshot`` is sent once on connect, then an ``update`` on
every change. ``state`` holds ``rooms``, ``orders``, ``issues`` (priority
sorted) and computed ``stats``.

Security:

* A WebSocket connection must present a valid token (``?token=...``); without it
  the connection is rejected (:func:`common.security.require_token`).
* Only safe fields are emitted: a guest contributes nothing but their full name
  (embedded in the occupied room). Payment details and passport never reach the
  dashboard at all, so there is nothing sensitive to leak.
* Errors are handled safely; broker-callback failures never crash the service.

Run it (after the broker is up)::

    python -m dashboard.dashboard_service
"""

import asyncio
import datetime as dt
import json
import threading
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from common.broker_client import BrokerClient
from common.constants import (
    ACTIVITY_TICK_SECONDS,
    BIND_HOST,
    DASHBOARD_SERVICE_PORT,
    ORDER_DELIVERED,
    PRESENCE_PREFIX,
    PRESENCE_TTL_SECONDS,
    REQUEST_IN_PROGRESS,
    REQUEST_OPEN,
    STAFF_MONITOR_PERMISSION,
    TASK_CLEANING,
    ROOM_CLEAN,
    ROOM_CLEANING,
    ROOM_DIRTY,
    ROOM_OCCUPIED,
    TOPIC_CONCIERGE_REQUESTED,
    TOPIC_CONCIERGE_UPDATED,
    TOPIC_GUEST_CHECKED_IN,
    TOPIC_MAINTENANCE_ASSIGNED,
    TOPIC_MAINTENANCE_REPORTED,
    TOPIC_MAINTENANCE_RESOLVED,
    TOPIC_HOUSEKEEPING_TASK,
    TOPIC_ORDER_CREATED,
    TOPIC_ORDER_STATUS_CHANGED,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
    TOPIC_VIDEO_CALL_ENDED,
    TOPIC_VIDEO_CALL_REQUESTED,
    TASK_DONE,
)
from common.errors import AuthError
from common.logging_config import get_logger
from common.rest import install_exception_handlers
from common.jwt_utils import decode_token
from common.rbac import WILDCARD
from common.redis_client import get_redis
from common.security import require_token
from domain.reference import active_cleaning_tasks, room_views, staff_identity

LOGGER = get_logger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _iso_now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _activity_row(record, online, action, task):
    """Build an activity-board row for a staff member working on ``task``."""
    return {
        "user_id": record.get("user_id"),
        "name": record.get("name"),
        "role": record.get("role"),
        "role_label": record.get("role_label") or record.get("role"),
        "online": online,
        "action": action,
        "room_no": task.get("room_no"),
        "since": task.get("started_at"),
        "deadline": task.get("deadline"),
        "overdue": task.get("overdue", False),
    }


def _idle_row(record):
    """Build an activity-board row for an online staff member with no active work."""
    return {
        "user_id": record.get("user_id"),
        "name": record.get("name"),
        "role": record.get("role"),
        "role_label": record.get("role_label") or record.get("role"),
        "online": True,
        "action": "idle",
        "room_no": None,
        "since": record.get("last_seen"),
        "deadline": None,
        "overdue": False,
    }


class DashboardState:
    """Thread-safe live view of rooms, orders, issues, and guests.

    Broker callbacks (background thread) mutate the state while the WebSocket
    layer (event loop) reads snapshots, so all access is guarded by a lock.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._rooms = {}  # room_no -> room view
        self._orders = {}  # order_id -> order view
        self._issues = {}  # issue_id -> issue view
        self._concierge = {}  # request_id -> concierge request view
        self._calls = {}  # room -> incoming video call view
        self._guests = {}  # room_no -> guest record (internal; holds full_name)
        self._tasks = {}  # task_id -> cleaning task view
        self._load_initial_rooms()
        for task in active_cleaning_tasks():
            self._tasks[task["task_id"]] = task
        self._handlers = {
            TOPIC_GUEST_CHECKED_IN: self._on_checked_in,
            TOPIC_ROOM_VACATED: self._on_vacated,
            TOPIC_ROOM_STATUS_CHANGED: self._on_room_status,
            TOPIC_HOUSEKEEPING_TASK: self._on_task,
            TOPIC_ORDER_CREATED: self._on_order_created,
            TOPIC_ORDER_STATUS_CHANGED: self._on_order_status,
            TOPIC_MAINTENANCE_REPORTED: self._on_issue_reported,
            TOPIC_MAINTENANCE_ASSIGNED: self._on_issue_assigned,
            TOPIC_MAINTENANCE_RESOLVED: self._on_issue_resolved,
            TOPIC_CONCIERGE_REQUESTED: self._on_concierge,
            TOPIC_CONCIERGE_UPDATED: self._on_concierge,
            TOPIC_VIDEO_CALL_REQUESTED: self._on_video_requested,
            TOPIC_VIDEO_CALL_ENDED: self._on_video_ended,
        }

    def _load_initial_rooms(self):
        """Seed rooms (and occupied-room guests) from the database at startup."""
        for view in room_views():
            guest_name = view.pop("guest_name", None)
            room_no = view["room_no"]
            self._rooms[room_no] = view
            if view["status"] == "occupied" and guest_name:
                self._guests[room_no] = {
                    "guest_id": view.get("guest_id"),
                    "room_no": room_no,
                    "full_name": guest_name,
                    "room_type": view["room_type"],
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
        """Return the browser-safe state: rooms, orders, issues (sorted), stats.

        Only safe fields are emitted. A guest contributes nothing but their full
        name (embedded in the occupied room); payment details and passport never
        reach the dashboard at all, so there is nothing sensitive to strip.
        """
        with self._lock:
            rooms = [
                self._room_out(room)
                for room in sorted(self._rooms.values(), key=lambda r: r["room_no"])
            ]
            orders = [self._order_out(order) for order in self._orders.values()]
            issues = [
                self._issue_out(issue)
                for issue in sorted(self._issues.values(), key=lambda i: i.get("priority", 99))
            ]
            concierge = [dict(req) for req in self._concierge.values()]
            return {
                "rooms": rooms,
                "orders": orders,
                "issues": issues,
                "concierge": concierge,
                "calls": [dict(call) for call in self._calls.values()],
                "tasks": [dict(task) for task in self._tasks.values()],
                "stats": self._compute_stats(rooms, orders, issues, concierge),
            }

    def _room_out(self, room):
        """Compose a fresh, browser-safe room dict (guest full name only)."""
        guest = self._guests.get(room["room_no"])
        return {
            "room_no": room["room_no"],
            "room_type": room["room_type"],
            "floor": room["floor"],
            "near_elevator": room["near_elevator"],
            "status": room["status"],
            "last_cleaned_at": room["last_cleaned_at"],
            "guest_name": guest["full_name"] if guest else None,
        }

    def _order_out(self, order):
        """Return a fresh copy of an order view (avoids cross-thread mutation)."""
        return {
            "order_id": order["order_id"],
            "room_no": order["room_no"],
            "items": list(order["items"]),
            "status": order["status"],
            "total": order["total"],
        }

    def _issue_out(self, issue):
        """Return a fresh copy of an issue view."""
        return {
            "issue_id": issue["issue_id"],
            "room_no": issue["room_no"],
            "urgency": issue["urgency"],
            "priority": issue["priority"],
            "status": issue["status"],
            "technician": issue["technician"],
        }

    def _compute_stats(self, rooms, orders, issues, concierge):
        """Aggregate the headline counts shown on the dashboard stat cards."""
        return {
            "total_rooms": len(rooms),
            "occupied": sum(1 for r in rooms if r["status"] == ROOM_OCCUPIED),
            "available": sum(1 for r in rooms if r["status"] == ROOM_CLEAN),
            "dirty_or_cleaning": sum(
                1 for r in rooms if r["status"] in (ROOM_DIRTY, ROOM_CLEANING)
            ),
            "open_issues": len(issues),
            "active_orders": len(orders),
            "concierge_open": len(concierge),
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

    def _on_task(self, payload):
        """Track a cleaning task; drop it once done (no longer active)."""
        task_id = payload.get("task_id")
        if not task_id:
            return
        if payload.get("status") == TASK_DONE:
            self._tasks.pop(task_id, None)
            return
        self._tasks[task_id] = dict(payload)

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

    def _on_concierge(self, payload):
        """Track a concierge request; drop it once done."""
        request_id = payload.get("request_id")
        if payload.get("status") == "done":
            self._concierge.pop(request_id, None)
            return
        self._concierge[request_id] = {
            "request_id": request_id,
            "room_no": payload.get("room_no"),
            "kind": payload.get("kind"),
            "status": payload.get("status"),
            "details": payload.get("details", ""),
        }

    def _on_video_requested(self, payload):
        """Track an incoming video call."""
        room = payload.get("room")
        if room:
            self._calls[room] = {
                "room": room,
                "caller_name": payload.get("caller_name"),
                "target_role": payload.get("target_role"),
            }

    def _on_video_ended(self, payload):
        """Drop a finished video call."""
        self._calls.pop(payload.get("room"), None)


class ConnectionManager:
    """Tracks active WebSocket clients (with their permissions) and broadcasts.

    All methods run on the asyncio event loop, so the connection map needs no
    extra locking. Each connection records the caller's permission set so the
    sensitive staff-activity board can be pushed to admins/managers only.
    """

    def __init__(self):
        self._connections = {}  # websocket -> set(permissions)

    async def connect(self, websocket, perms):
        """Accept and register a WebSocket connection with its permissions."""
        await websocket.accept()
        self._connections[websocket] = set(perms or [])

    def disconnect(self, websocket):
        """Forget a WebSocket connection."""
        self._connections.pop(websocket, None)

    @staticmethod
    def _can_monitor(perms):
        """Whether a permission set may receive the staff-activity board."""
        return WILDCARD in perms or STAFF_MONITOR_PERMISSION in perms

    async def broadcast(self, message):
        """Send ``message`` to every client, dropping any that fail."""
        await self._send_to(list(self._connections), message)

    async def broadcast_activity(self, message):
        """Send ``message`` only to connections allowed to monitor staff."""
        targets = [ws for ws, perms in self._connections.items() if self._can_monitor(perms)]
        await self._send_to(targets, message)

    async def _send_to(self, sockets, message):
        dead = []
        for websocket in sockets:
            try:
                await websocket.send_json(message)
            except Exception:  # a broken client must not stop the broadcast
                dead.append(websocket)
        for websocket in dead:
            self._connections.pop(websocket, None)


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

    def snapshot_message(self):
        """Return the one-time full-state envelope sent right after connecting."""
        return {"type": "snapshot", "state": self._state.public_snapshot()}

    def _on_event(self, topic, payload):
        """Broker callback: update state, then broadcast the new state."""
        try:
            self._state.apply(topic, payload)
        except Exception:  # never let a bad event crash the listener thread
            LOGGER.exception("Failed to apply event on %s", topic)
            return
        self._broadcast()

    def _broadcast(self):
        """Schedule a state + activity broadcast on the event loop (from the broker thread)."""
        if self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(self._emit(), self._loop)

    async def _emit(self):
        """Push the live state to everyone and the staff-activity board to admins."""
        await self.manager.broadcast({"type": "update", "state": self._state.public_snapshot()})
        await self._emit_activity()

    async def _emit_activity(self):
        """Recompute and push the staff-activity board to admin/manager connections."""
        board = await self.build_activity()
        await self.manager.broadcast_activity({"type": "activity", "board": board})

    async def run_ticker(self):
        """Refresh the activity board on a timer so presence/overdue stay live."""
        while True:
            await asyncio.sleep(ACTIVITY_TICK_SECONDS)
            try:
                await self._emit_activity()
            except Exception:  # a transient failure must not kill the ticker
                LOGGER.exception("Activity tick failed")

    # -- presence (Redis) ---------------------------------------------------

    async def presence_touch(self, claims):
        """Mark a connected staff member online (refreshing their TTL heartbeat)."""
        uid = claims.get("sub")
        if not uid:
            return
        redis = get_redis()
        raw = await redis.get(PRESENCE_PREFIX + uid)
        if raw:
            record = json.loads(raw)
            record["last_seen"] = _iso_now()
        else:
            ident = staff_identity(uid)
            record = {
                "user_id": uid,
                "name": ident[0] if ident else claims.get("email", "user"),
                "role": ident[1] if ident else claims.get("role", ""),
                "role_label": ident[2] if ident else claims.get("role", ""),
                "last_seen": _iso_now(),
            }
        await redis.set(PRESENCE_PREFIX + uid, json.dumps(record), ex=PRESENCE_TTL_SECONDS)

    async def presence_clear(self, claims):
        """Drop a staff member's presence on disconnect."""
        uid = claims.get("sub")
        if uid:
            await get_redis().delete(PRESENCE_PREFIX + uid)

    # -- activity board -----------------------------------------------------

    async def build_activity(self):
        """Combine Redis presence with live work (cleaning/repair) into a board."""
        redis = get_redis()
        online = {}
        async for key in redis.scan_iter(match=PRESENCE_PREFIX + "*"):
            raw = await redis.get(key)
            if not raw:
                continue
            try:
                record = json.loads(raw)
            except ValueError:
                continue
            online[record["user_id"]] = record

        snap = self._state.public_snapshot()
        cleaning = {
            task["assigned_to"]: task
            for task in snap["tasks"]
            if task.get("status") == TASK_CLEANING and task.get("assigned_to")
        }
        repairs = [i for i in snap["issues"] if i.get("status") == REQUEST_IN_PROGRESS]

        board, seen = [], set()
        for uid, record in online.items():
            seen.add(uid)
            task = cleaning.get(uid)
            if task:
                board.append(_activity_row(record, True, "cleaning", task))
            else:
                board.append(_idle_row(record))
        for uid, task in cleaning.items():
            if uid in seen:  # working, but their heartbeat expired -> show offline
                continue
            offline = {
                "user_id": uid,
                "name": task.get("assigned_to_name") or "cleaner",
                "role": "housekeeper",
                "role_label": "Housekeeper",
            }
            board.append(_activity_row(offline, False, "cleaning", task))
        for issue in repairs:
            board.append(
                {
                    "user_id": None,
                    "name": issue.get("technician") or "technician",
                    "role": "technician",
                    "role_label": "Technician",
                    "online": True,
                    "action": "repair",
                    "room_no": issue.get("room_no"),
                    "since": None,
                    "deadline": None,
                    "overdue": False,
                }
            )
        board.sort(key=lambda row: (row["action"] == "idle", row["name"] or ""))
        return board


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Dashboard")
dashboard = DashboardService()
install_exception_handlers(app)  # global safe error handling for HTTP endpoints


@app.on_event("startup")
async def _startup():
    """Capture the event loop, connect to the broker, and start the activity ticker."""
    dashboard.set_loop(asyncio.get_running_loop())
    dashboard.start()
    asyncio.create_task(dashboard.run_ticker())


@app.get("/")
def index():
    """Serve the dashboard page (the token is entered there, not required here)."""
    return FileResponse(STATIC_DIR / "index.html")


def _ws_claims(token):
    """Return the access-token claims, a stub for the legacy token, or None."""
    try:
        require_token(token)  # legacy static token (back-compat): no identity
        return {"sub": None, "perms": []}
    except AuthError:
        pass
    try:
        claims = decode_token(token)
        if claims.get("type") == "access":
            return claims
    except AuthError:
        pass
    return None


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Stream live state to a browser; mark the user present; reject bad tokens."""
    token = websocket.query_params.get("token", "")
    claims = _ws_claims(token)
    if claims is None:
        LOGGER.warning("Rejected WebSocket connection: invalid token")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    perms = claims.get("perms", [])
    await dashboard.manager.connect(websocket, perms)
    await dashboard.presence_touch(claims)
    try:
        await websocket.send_json(dashboard.snapshot_message())  # full snapshot once
        if dashboard.manager._can_monitor(set(perms)):
            await dashboard._emit_activity()  # send the activity board to admins on connect
        while True:
            await websocket.receive_text()  # client heartbeat keeps presence alive
            await dashboard.presence_touch(claims)
    except WebSocketDisconnect:
        dashboard.manager.disconnect(websocket)
        await dashboard.presence_clear(claims)
    except Exception:  # any other failure: log and drop the client safely
        LOGGER.exception("WebSocket client error")
        dashboard.manager.disconnect(websocket)
        await dashboard.presence_clear(claims)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def main():
    """Run the dashboard with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=DASHBOARD_SERVICE_PORT)


if __name__ == "__main__":
    main()
