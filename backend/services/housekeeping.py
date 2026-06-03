"""Housekeeping service for HotelOS — PostgreSQL backed.

Owns ``housekeeping_tasks``. When a room is vacated it **auto-creates a cleaning
task and assigns it to the least-loaded active cleaner** (round-robin on ties),
notifying them. A cleaner works only their own tasks:

* start  -> ``started_at`` set, status CLEANING, a 1-hour deadline, room locked;
* finish -> a **mandatory completion photo** (media id) is required, status CLEAN.

Past the deadline a task is *overdue* (surfaced to admins). Completed tasks and
their photos are append-only evidence — there is no edit/delete path. A legacy
``/clean/{room_no}`` fast-path (no photo) is kept for back-compatibility. Run::

    python -m services.housekeeping   # broker + postgres must be running
"""

import datetime as dt
import threading
import time
import uuid

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import func, select

from auth.models import Role, User
from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    CLEAN_DURATION_SECONDS,
    HOUSEKEEPER_ROLE_NAME,
    HOUSEKEEPING_DEADLINE_MINUTES,
    HOUSEKEEPING_OVERDUE_CHECK_SECONDS,
    HOUSEKEEPING_SERVICE_PORT,
    ROOM_CLEAN,
    ROOM_CLEANING,
    ROOM_DIRTY,
    TASK_ACTIVE_STATES,
    TASK_ASSIGNED,
    TASK_CLEANING,
    TASK_DONE,
    TOPIC_HOUSEKEEPING_TASK,
    TOPIC_ROOM_STATUS_CHANGED,
    TOPIC_ROOM_VACATED,
)
from common.db_sync import SessionLocal
from common.errors import ForbiddenError, NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no
from domain.models import HousekeepingTask, MediaAsset, Notification, Room, StaffWarning
from domain.reference import room_numbers, staff_identity

LOGGER = get_logger(__name__)

_MIN_DT = dt.datetime.min.replace(tzinfo=dt.timezone.utc)


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _iso(value):
    return value.isoformat() if value else None


class CompleteRequest(BaseModel):
    """Completion payload: the mandatory photo's media id."""

    photo_media_id: str


class HousekeepingService:
    """Auto-assigns cleaning tasks and tracks them through to a photo-backed finish."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker, subscribe to vacated rooms, and sweep dirty rooms."""
        self._broker.connect()
        self._broker.subscribe(TOPIC_ROOM_VACATED, self._on_room_vacated)
        LOGGER.info("Housekeeping service connected to broker")
        self._sweep_dirty_rooms()  # ensure every already-dirty room has a task
        watcher = threading.Thread(target=self._overdue_loop, daemon=True)
        watcher.start()

    def _overdue_loop(self):
        """Periodically auto-warn cleaners whose in-progress room passed the deadline."""
        while True:
            time.sleep(HOUSEKEEPING_OVERDUE_CHECK_SECONDS)
            try:
                self._check_overdue()
            except Exception:  # a transient failure must not kill the watcher
                LOGGER.exception("Overdue check failed")

    def _check_overdue(self):
        """Warn (once) for every cleaning task that has run past its 1-hour deadline.

        Each overdue task records an automatic ``staff_warnings`` entry and an
        in-app notification for the cleaner, and is marked so it is warned only
        once. The overdue count then feeds the cleaner's leaderboard rating.
        """
        now = _now()
        warned = []
        with SessionLocal() as session:
            tasks = session.scalars(
                select(HousekeepingTask)
                .where(
                    HousekeepingTask.status == TASK_CLEANING,
                    HousekeepingTask.overdue_warned.is_(False),
                    HousekeepingTask.deadline.isnot(None),
                    HousekeepingTask.deadline < now,
                )
                .with_for_update()
            ).all()
            for task in tasks:
                task.overdue_warned = True
                name = task.assigned_to_name or "cleaner"
                message = (
                    f"Room {task.room_no} cleaning exceeded the "
                    f"{HOUSEKEEPING_DEADLINE_MINUTES}-minute deadline."
                )
                if task.assigned_to:
                    session.add(
                        StaffWarning(
                            user_id=task.assigned_to,
                            staff_name=name,
                            issued_by="system",
                            issued_by_name="System",
                            message=message,
                        )
                    )
                    session.add(
                        Notification(
                            channel="inapp",
                            recipient=name[:160],
                            subject="Cleaning overdue",
                            body=message,
                            status="sent",
                            provider="inapp",
                        )
                    )
                warned.append(self._task_view(task))
            session.commit()
        for view in warned:
            self._publish_task(view)
        if warned:
            LOGGER.info("Auto-warned %d overdue cleaning task(s)", len(warned))

    def _sweep_dirty_rooms(self):
        """Create + auto-assign a task for any DIRTY room that has no active task."""
        views = []
        with SessionLocal() as session:
            dirty = session.scalars(
                select(Room.room_no).where(Room.status == ROOM_DIRTY)
            ).all()
            active = set(
                session.scalars(
                    select(HousekeepingTask.room_no).where(
                        HousekeepingTask.status.in_(TASK_ACTIVE_STATES)
                    )
                ).all()
            )
            for room_no in dirty:
                if room_no in active:
                    continue
                cleaner_id, cleaner_name = self._pick_cleaner(session)
                task = HousekeepingTask(
                    room_no=room_no,
                    status=TASK_ASSIGNED,
                    assigned_to=cleaner_id,
                    assigned_to_name=cleaner_name,
                )
                session.add(task)
                session.flush()
                views.append(self._task_view(task))
            session.commit()
        for view in views:
            self._publish_task(view)
        if views:
            LOGGER.info("Swept %d dirty room(s) into the cleaning queue", len(views))

    # -- auto-assignment ----------------------------------------------------

    def _on_room_vacated(self, topic, payload):
        """Queue a vacated room and assign it to the least-loaded cleaner."""
        if not isinstance(payload, dict) or "room_no" not in payload:
            LOGGER.warning("Malformed room.vacated payload: %r", payload)
            return
        room_no = payload["room_no"]
        with SessionLocal() as session:
            active = session.scalar(
                select(HousekeepingTask.id).where(
                    HousekeepingTask.room_no == room_no,
                    HousekeepingTask.status.in_(TASK_ACTIVE_STATES),
                )
            )
            if active is not None:
                return  # already queued
            cleaner_id, cleaner_name = self._pick_cleaner(session)
            task = HousekeepingTask(
                room_no=room_no,
                status=TASK_ASSIGNED,
                assigned_to=cleaner_id,
                assigned_to_name=cleaner_name,
            )
            session.add(task)
            session.commit()
            session.refresh(task)
            view = self._task_view(task)
        self._publish_task(view)
        LOGGER.info("Room %s assigned to %s", room_no, cleaner_name or "(unassigned)")

    def _pick_cleaner(self, session):
        """Return (user_id, name) of the least-loaded active cleaner, round-robin on ties."""
        cleaners = session.execute(
            select(User.id, User.full_name)
            .join(Role, Role.id == User.role_id)
            .where(Role.name == HOUSEKEEPER_ROLE_NAME, User.is_active.is_(True))
        ).all()
        if not cleaners:
            return None, None
        load = dict(
            session.execute(
                select(HousekeepingTask.assigned_to, func.count())
                .where(HousekeepingTask.status.in_(TASK_ACTIVE_STATES))
                .group_by(HousekeepingTask.assigned_to)
            ).all()
        )
        last = dict(
            session.execute(
                select(HousekeepingTask.assigned_to, func.max(HousekeepingTask.created_at))
                .group_by(HousekeepingTask.assigned_to)
            ).all()
        )

        def rank(cleaner):
            cid = str(cleaner[0])
            return (load.get(cid, 0), last.get(cid) or _MIN_DT, cid)

        best = min(cleaners, key=rank)
        return str(best[0]), best[1]

    # -- cleaner flow (own tasks only) --------------------------------------

    def mine(self, user_id):
        """Return the calling cleaner's own active tasks (row-level scope)."""
        with SessionLocal() as session:
            tasks = session.scalars(
                select(HousekeepingTask)
                .where(
                    HousekeepingTask.assigned_to == user_id,
                    HousekeepingTask.status.in_(TASK_ACTIVE_STATES),
                )
                .order_by(HousekeepingTask.created_at)
            ).all()
            return [self._task_view(t) for t in tasks]

    def start_task(self, task_id, user_id):
        """Start (and claim) a cleaning task.

        Any free cleaner may pick up any waiting room — starting it claims the
        task for the caller, locks the room to them, and sets the 1-hour
        deadline. A room already being cleaned by someone else cannot be taken.
        """
        with SessionLocal() as session:
            task = self._get_task(session, task_id, for_update=True)
            if task.status == TASK_CLEANING:
                if task.assigned_to == user_id:
                    raise ValidationError("You are already cleaning this room.")
                raise ForbiddenError("Another cleaner is already cleaning this room.")
            if task.status != TASK_ASSIGNED:
                raise ValidationError(f"Task is '{task.status}'.")
            now = _now()
            if task.assigned_to != user_id:  # claim it for whoever starts
                ident = staff_identity(user_id)
                task.assigned_to = user_id
                if ident:
                    task.assigned_to_name = ident[0]
            task.status = TASK_CLEANING
            task.started_at = now
            task.deadline = now + dt.timedelta(minutes=HOUSEKEEPING_DEADLINE_MINUTES)
            room_no = task.room_no
            view = self._task_view(task)
            session.commit()
        self._publish_status(room_no, ROOM_CLEANING)
        self._publish_task(view)
        LOGGER.info("Task %s started (room %s) by %s", task_id, room_no, user_id)
        return view

    def complete_task(self, task_id, user_id, photo_media_id):
        """Cleaner finishes a task: a real completion photo is mandatory; room CLEAN."""
        if not photo_media_id:
            raise ValidationError("A completion photo is required.")
        with SessionLocal() as session:
            if self._media_missing(session, photo_media_id):
                raise ValidationError("Completion photo not found; upload it first.")
            task = self._get_task(session, task_id, for_update=True)
            self._require_owner(task, user_id)
            if task.status != TASK_CLEANING:
                raise ValidationError(f"Task must be in progress to finish (is '{task.status}').")
            task.status = TASK_DONE
            task.completed_at = _now()
            task.photo_media_id = photo_media_id
            room_no = task.room_no
            view = self._task_view(task)
            session.commit()
        self._publish_status(room_no, ROOM_CLEAN, timestamp=_now().isoformat())
        self._publish_task(view)
        LOGGER.info("Task %s completed with photo %s (room %s)", task_id, photo_media_id, room_no)
        return view

    def _media_missing(self, session, photo_media_id):
        """Return whether the referenced photo does not exist (anti-forgery check)."""
        try:
            key = uuid.UUID(str(photo_media_id))
        except (ValueError, TypeError):
            return True
        return session.get(MediaAsset, key) is None

    def _require_owner(self, task, user_id):
        """Enforce that a cleaner may only act on their own task."""
        if task.assigned_to != user_id:
            raise ForbiddenError("This task is assigned to another cleaner.")

    def _get_task(self, session, task_id, for_update=False):
        """Load a task by id (optionally FOR UPDATE), or raise NotFoundError."""
        try:
            key = uuid.UUID(str(task_id))
        except (ValueError, TypeError):
            raise NotFoundError(f"No such task: {task_id}")
        query = select(HousekeepingTask).where(HousekeepingTask.id == key)
        if for_update:
            query = query.with_for_update()
        task = session.scalar(query)
        if task is None:
            raise NotFoundError(f"No such task: {task_id}")
        return task

    def tasks_snapshot(self):
        """Return all active cleaning tasks (admin/supervisor overview)."""
        with SessionLocal() as session:
            tasks = session.scalars(
                select(HousekeepingTask)
                .where(HousekeepingTask.status.in_(TASK_ACTIVE_STATES))
                .order_by(HousekeepingTask.created_at)
            ).all()
            return [self._task_view(t) for t in tasks]

    def _task_view(self, task):
        """Return a task as a plain dict; ``overdue`` is computed live."""
        overdue = (
            task.status == TASK_CLEANING
            and task.deadline is not None
            and _now() > task.deadline
        )
        return {
            "task_id": str(task.id),
            "room_no": task.room_no,
            "status": task.status,
            "assigned_to": task.assigned_to,
            "assigned_to_name": task.assigned_to_name,
            "started_at": _iso(task.started_at),
            "deadline": _iso(task.deadline),
            "completed_at": _iso(task.completed_at),
            "photo_media_id": task.photo_media_id,
            "overdue": overdue,
        }

    def _publish_task(self, view):
        """Announce a task change (dashboard renders it; notifications alert the cleaner)."""
        self._broker.publish(TOPIC_HOUSEKEEPING_TASK, view)

    # -- legacy fast-path (kept for back-compat; no photo) ------------------

    def clean(self, room_no):
        """Legacy two-phase clean of a queued room (supervisor fast-path, no photo)."""
        room_no = self._claim_task(room_no)
        self._publish_status(room_no, ROOM_CLEANING)
        timer = threading.Timer(CLEAN_DURATION_SECONDS, self._finish_cleaning, args=(room_no,))
        timer.daemon = True
        timer.start()
        return room_no

    def _claim_task(self, room_no):
        """Mark the room's assigned task in-progress (legacy)."""
        room_no = validate_room_no(room_no, room_numbers())
        with SessionLocal() as session:
            task = session.scalar(
                select(HousekeepingTask)
                .where(HousekeepingTask.room_no == room_no, HousekeepingTask.status == TASK_ASSIGNED)
                .with_for_update()
            )
            if task is None:
                raise ValidationError(f"Room {room_no} is not in the cleaning queue.")
            task.status = TASK_CLEANING
            task.started_at = _now()
            session.commit()
        return room_no

    def _finish_cleaning(self, room_no):
        """Legacy phase 2: mark the task done and announce the room is CLEAN."""
        with SessionLocal() as session:
            task = session.scalar(
                select(HousekeepingTask)
                .where(HousekeepingTask.room_no == room_no, HousekeepingTask.status == TASK_CLEANING)
                .with_for_update()
            )
            if task is not None:
                task.status = TASK_DONE
                task.completed_at = _now()
                session.commit()
        self._publish_status(room_no, ROOM_CLEAN, timestamp=_now().isoformat())
        LOGGER.info("Room %s cleaned (legacy)", room_no)

    def _publish_status(self, room_no, new_status, timestamp=None):
        """Publish a room.status_changed event for Reception/Dashboard."""
        payload = {"room_no": room_no, "status": new_status}
        if timestamp is not None:
            payload["timestamp"] = timestamp
        self._broker.publish(TOPIC_ROOM_STATUS_CHANGED, payload)
        LOGGER.info("Room %s -> %s", room_no, new_status)

    def queue_snapshot(self):
        """Return the room numbers with an active cleaning task (FIFO)."""
        with SessionLocal() as session:
            return list(
                session.scalars(
                    select(HousekeepingTask.room_no)
                    .where(HousekeepingTask.status.in_(TASK_ACTIVE_STATES))
                    .order_by(HousekeepingTask.created_at)
                ).all()
            )


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Housekeeping Service")
service = HousekeepingService()
install_exception_handlers(app)


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


@app.get("/mine")
def my_tasks(claims=Depends(require_permission("housekeeping:view"))):
    """Return the calling cleaner's own active cleaning tasks."""
    return {"ok": True, "tasks": service.mine(claims.get("sub"))}


@app.get("/tasks")
def all_tasks(_=Depends(require_permission("housekeeping:view"))):
    """Return all active cleaning tasks (supervisor/admin overview, incl. overdue)."""
    return {"ok": True, "tasks": service.tasks_snapshot()}


@app.post("/tasks/{task_id}/start")
def start_task(task_id: str, claims=Depends(require_permission("housekeeping:update"))):
    """Cleaner starts their assigned task (locks the room, starts the 1-hour timer)."""
    return {"ok": True, "task": service.start_task(task_id, claims.get("sub"))}


@app.post("/tasks/{task_id}/complete")
def complete_task(
    task_id: str,
    body: CompleteRequest,
    claims=Depends(require_permission("housekeeping:update")),
):
    """Cleaner finishes their task — a completion photo (media id) is mandatory."""
    return {
        "ok": True,
        "task": service.complete_task(task_id, claims.get("sub"), body.photo_media_id),
    }


@app.post("/clean/{room_no}")
def clean(room_no: int, _=Depends(require_permission("housekeeping:update"))):
    """Legacy fast-path: start cleaning a queued room (publishes CLEANING, then CLEAN)."""
    return {"ok": True, "room_no": service.clean(room_no), "status": ROOM_CLEANING}


@app.get("/queue")
def queue(_=Depends(require_permission("housekeeping:view"))):
    """Return the current cleaning queue (rooms with an active task)."""
    return {"ok": True, "queue": service.queue_snapshot()}


def main():
    """Run the housekeeping service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=HOUSEKEEPING_SERVICE_PORT)


if __name__ == "__main__":
    main()
