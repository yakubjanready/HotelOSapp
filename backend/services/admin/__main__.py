"""Admin service for HotelOS — reports, audit log, and settings.

Owns ``settings`` (writes) and reads ``audit_logs`` (written by the gateway).
Computes hotel KPIs (occupancy, ADR, RevPAR, revenue) from the domain tables.
Read-only on domain data. Run it with::

    python -m services.admin   # postgres must be running
"""

import datetime as dt
from collections import defaultdict
from typing import Optional

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import func, select

from common.constants import ADMIN_SERVICE_PORT, BIND_HOST, TASK_DONE
from common.db_sync import SessionLocal
from common.errors import NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from domain.models import (
    AuditLog,
    HousekeepingTask,
    MaintenanceRequest,
    Notification,
    Order,
    Payment,
    Reservation,
    Room,
    Setting,
    StaffShift,
    StaffWarning,
)
from domain.reference import staff_directory, staff_identity


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _iso(value):
    return value.isoformat() if value else None

LOGGER = get_logger(__name__)


class SettingIn(BaseModel):
    """A settings update payload."""

    value: str


class ClockBody(BaseModel):
    """Optional reason given at clock-in / clock-out."""

    reason: Optional[str] = None


class WarningBody(BaseModel):
    """A manager's warning to a staff member."""

    user_id: str
    message: str


class AdminService:
    """Read-side KPIs/audit plus settings management (PostgreSQL)."""

    def reports_summary(self):
        """Compute the headline operating KPIs."""
        with SessionLocal() as session:
            total = session.scalar(select(func.count()).select_from(Room)) or 0
            occupied = (
                session.scalar(
                    select(func.count()).select_from(Room).where(Room.status == "occupied")
                )
                or 0
            )
            adr = float(
                session.scalar(
                    select(func.avg(Reservation.nightly_rate)).where(
                        Reservation.status == "in_house"
                    )
                )
                or 0
            )
            revenue = float(
                session.scalar(
                    select(func.coalesce(func.sum(Payment.amount), 0)).where(
                        Payment.status == "succeeded"
                    )
                )
                or 0
            )
            open_issues = (
                session.scalar(
                    select(func.count())
                    .select_from(MaintenanceRequest)
                    .where(MaintenanceRequest.status != "resolved")
                )
                or 0
            )
            active_orders = (
                session.scalar(
                    select(func.count()).select_from(Order).where(Order.status != "delivered")
                )
                or 0
            )
        occupancy = occupied / total if total else 0.0
        return {
            "total_rooms": total,
            "occupied": occupied,
            "occupancy_rate": round(occupancy, 4),
            "adr": round(adr, 2),
            "revpar": round(adr * occupancy, 2),
            "revenue": round(revenue, 2),
            "open_issues": open_issues,
            "active_orders": active_orders,
        }

    def audit(self, limit=50):
        """Return the most recent audit entries."""
        with SessionLocal() as session:
            rows = session.scalars(
                select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
            ).all()
            return [
                {
                    "user_id": r.user_id,
                    "role": r.user_role,
                    "action": r.action,
                    "path": r.path,
                    "status": r.status_code,
                    "at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    def settings(self):
        """Return all settings as a flat dict."""
        with SessionLocal() as session:
            return {s.key: s.value for s in session.scalars(select(Setting)).all()}

    def set_setting(self, key, value):
        """Insert or update a single setting."""
        with SessionLocal() as session:
            setting = session.get(Setting, key)
            if setting is None:
                session.add(Setting(key=key, value=value))
            else:
                setting.value = value
            session.commit()
        return {key: value}

    # -- attendance (shifts) ------------------------------------------------

    def _identity(self, claims):
        """Resolve (user_id, name, role) for the caller from the token + DB."""
        uid = claims.get("sub")
        ident = staff_identity(uid) if uid else None
        if ident:
            return uid, ident[0], ident[1]
        return uid, claims.get("email", "user"), claims.get("role", "")

    def _shift_view(self, shift):
        return {
            "id": str(shift.id),
            "user_id": shift.user_id,
            "staff_name": shift.staff_name,
            "role": shift.role,
            "clock_in": _iso(shift.clock_in),
            "clock_out": _iso(shift.clock_out),
            "reason": shift.reason,
            "open": shift.clock_out is None,
        }

    def clock_in(self, claims, reason):
        """Open a shift for the caller (rejects a double clock-in)."""
        uid, name, role = self._identity(claims)
        with SessionLocal() as session:
            if session.scalar(
                select(StaffShift.id).where(StaffShift.user_id == uid, StaffShift.clock_out.is_(None))
            ):
                raise ValidationError("You are already clocked in.")
            shift = StaffShift(user_id=uid, staff_name=name, role=role, clock_in=_now(), reason=reason)
            session.add(shift)
            session.commit()
            session.refresh(shift)
            view = self._shift_view(shift)
        LOGGER.info("Clock-in: %s", name)
        return view

    def clock_out(self, claims, reason):
        """Close the caller's open shift, recording the reason."""
        uid, name, _ = self._identity(claims)
        with SessionLocal() as session:
            shift = session.scalar(
                select(StaffShift)
                .where(StaffShift.user_id == uid, StaffShift.clock_out.is_(None))
                .order_by(StaffShift.clock_in.desc())
                .with_for_update()
            )
            if shift is None:
                raise ValidationError("You are not clocked in.")
            shift.clock_out = _now()
            if reason:
                shift.reason = reason
            session.commit()
            session.refresh(shift)
            view = self._shift_view(shift)
        LOGGER.info("Clock-out: %s", name)
        return view

    def my_shift(self, uid):
        """Return the caller's open shift, or None."""
        with SessionLocal() as session:
            shift = session.scalar(
                select(StaffShift).where(StaffShift.user_id == uid, StaffShift.clock_out.is_(None))
            )
            return self._shift_view(shift) if shift else None

    def shifts(self, limit=50):
        """Return recent shift records (admin view of who clocked in/out, when, why)."""
        with SessionLocal() as session:
            rows = session.scalars(
                select(StaffShift).order_by(StaffShift.clock_in.desc()).limit(limit)
            ).all()
            return [self._shift_view(s) for s in rows]

    # -- leaderboard --------------------------------------------------------

    def leaderboard(self):
        """Rank cleaners by completed tasks, average duration, on-time %, and overdue count."""
        with SessionLocal() as session:
            tasks = session.scalars(
                select(HousekeepingTask).where(
                    HousekeepingTask.status == TASK_DONE, HousekeepingTask.assigned_to.isnot(None)
                )
            ).all()
            overdue_counts = dict(
                session.execute(
                    select(HousekeepingTask.assigned_to, func.count())
                    .where(
                        HousekeepingTask.overdue_warned.is_(True),
                        HousekeepingTask.assigned_to.isnot(None),
                    )
                    .group_by(HousekeepingTask.assigned_to)
                ).all()
            )
        agg = {}
        for task in tasks:
            if not task.started_at or not task.completed_at:
                continue
            row = agg.setdefault(
                task.assigned_to,
                {"name": task.assigned_to_name, "completed": 0, "total_sec": 0.0, "ontime": 0, "deadlined": 0},
            )
            row["completed"] += 1
            row["total_sec"] += (task.completed_at - task.started_at).total_seconds()
            if task.deadline:
                row["deadlined"] += 1
                if task.completed_at <= task.deadline:
                    row["ontime"] += 1
        board = [
            {
                "user_id": uid,
                "name": row["name"],
                "completed": row["completed"],
                "avg_minutes": round(row["total_sec"] / row["completed"] / 60, 1),
                "on_time_pct": round(100 * row["ontime"] / row["deadlined"]) if row["deadlined"] else None,
                "overdue": overdue_counts.get(uid, 0),
            }
            for uid, row in agg.items()
        ]
        # More completed and on-time rank higher; overdue tasks drag the rating down.
        board.sort(key=lambda r: (-r["completed"], -(r["on_time_pct"] or 0), r["overdue"]))
        return board

    # -- statistics ---------------------------------------------------------

    def stats(self, days=7):
        """Per-day guest arrivals/departures plus the headline KPI summary."""
        today = _now().date()
        arrivals, departures = defaultdict(int), defaultdict(int)
        with SessionLocal() as session:
            for check_in, check_out in session.execute(
                select(Reservation.check_in, Reservation.check_out)
            ).all():
                if check_in:
                    arrivals[check_in.date()] += 1
                if check_out:
                    departures[check_out.date()] += 1
        series = []
        for offset in range(days - 1, -1, -1):
            day = today - dt.timedelta(days=offset)
            series.append(
                {
                    "date": day.isoformat(),
                    "arrivals": arrivals.get(day, 0),
                    "departures": departures.get(day, 0),
                }
            )
        return {"series": series, "summary": self.reports_summary()}

    # -- warnings (append-only) ---------------------------------------------

    def _warning_view(self, warning):
        return {
            "id": str(warning.id),
            "user_id": warning.user_id,
            "staff_name": warning.staff_name,
            "issued_by_name": warning.issued_by_name,
            "message": warning.message,
            "at": _iso(warning.created_at),
        }

    def create_warning(self, claims, user_id, message):
        """Record a manager's warning and notify the staff member (append-only)."""
        message = (message or "").strip()
        if not message:
            raise ValidationError("Warning message is required.")
        target = staff_identity(user_id)
        if target is None:
            raise NotFoundError("Staff member not found.")
        issuer_uid, issuer_name, _ = self._identity(claims)
        with SessionLocal() as session:
            warning = StaffWarning(
                user_id=user_id,
                staff_name=target[0],
                issued_by=issuer_uid,
                issued_by_name=issuer_name,
                message=message[:500],
            )
            session.add(warning)
            session.add(
                Notification(
                    channel="inapp",
                    recipient=target[0][:160],
                    subject="Warning from management",
                    body=message[:500],
                    status="sent",
                    provider="inapp",
                )
            )
            session.commit()
            session.refresh(warning)
            view = self._warning_view(warning)
        LOGGER.info("Warning issued to %s by %s", target[0], issuer_name)
        return view

    def warnings(self, limit=50):
        """Return recent warnings (manager/admin view)."""
        with SessionLocal() as session:
            rows = session.scalars(
                select(StaffWarning).order_by(StaffWarning.created_at.desc()).limit(limit)
            ).all()
            return [self._warning_view(w) for w in rows]


service = AdminService()
app = FastAPI(title="HotelOS Admin Service")
install_exception_handlers(app)


@app.get("/reports/summary")
def reports_summary(_=Depends(require_permission("reports:view"))):
    """Return the operating KPI summary."""
    return {"ok": True, "summary": service.reports_summary()}


@app.get("/audit")
def audit(_=Depends(require_permission("audit:view"))):
    """Return the recent audit log."""
    return {"ok": True, "audit": service.audit()}


@app.get("/settings")
def get_settings_endpoint(_=Depends(require_permission("settings:view"))):
    """Return all settings."""
    return {"ok": True, "settings": service.settings()}


@app.put("/settings/{key}")
def put_setting(key: str, body: SettingIn, _=Depends(require_permission("settings:update"))):
    """Update (or create) a setting."""
    return {"ok": True, "setting": service.set_setting(key, body.value)}


# -- attendance (any staff clocks themselves; admins view all) ---------------
@app.post("/shifts/clock-in")
def clock_in(body: ClockBody, claims=Depends(require_permission("attendance:create"))):
    """Clock in (open a shift)."""
    return {"ok": True, "shift": service.clock_in(claims, body.reason)}


@app.post("/shifts/clock-out")
def clock_out(body: ClockBody, claims=Depends(require_permission("attendance:create"))):
    """Clock out (close the open shift), recording a reason."""
    return {"ok": True, "shift": service.clock_out(claims, body.reason)}


@app.get("/shifts/me")
def my_shift(claims=Depends(require_permission("attendance:create"))):
    """Return the caller's current open shift (or null)."""
    return {"ok": True, "shift": service.my_shift(claims.get("sub"))}


@app.get("/shifts")
def shifts(_=Depends(require_permission("attendance:view"))):
    """Return the recent attendance log (admin/manager)."""
    return {"ok": True, "shifts": service.shifts()}


@app.get("/leaderboard")
def leaderboard(_=Depends(require_permission("attendance:view"))):
    """Return the staff activity leaderboard."""
    return {"ok": True, "leaderboard": service.leaderboard()}


@app.get("/staff")
def staff(_=Depends(require_permission("attendance:view"))):
    """Return a read-only staff directory (name, role, status)."""
    return {"ok": True, "staff": staff_directory()}


@app.get("/reports/stats")
def reports_stats(days: int = 7, _=Depends(require_permission("reports:view"))):
    """Return per-day arrivals/departures plus the KPI summary."""
    return {"ok": True, "stats": service.stats(max(1, min(days, 31)))}


@app.post("/warnings")
def create_warning(body: WarningBody, claims=Depends(require_permission("warnings:create"))):
    """Issue a warning to a staff member (manager)."""
    return {"ok": True, "warning": service.create_warning(claims, body.user_id, body.message)}


@app.get("/warnings")
def warnings(_=Depends(require_permission("warnings:view"))):
    """Return recent warnings (manager/admin)."""
    return {"ok": True, "warnings": service.warnings()}


def main():
    """Run the admin service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=ADMIN_SERVICE_PORT)


if __name__ == "__main__":
    main()
