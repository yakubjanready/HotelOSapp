"""Admin service for HotelOS — reports, audit log, and settings.

Owns ``settings`` (writes) and reads ``audit_logs`` (written by the gateway).
Computes hotel KPIs (occupancy, ADR, RevPAR, revenue) from the domain tables.
Read-only on domain data. Run it with::

    python -m services.admin   # postgres must be running
"""

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import func, select

from common.constants import ADMIN_SERVICE_PORT, BIND_HOST
from common.db_sync import SessionLocal
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from domain.models import AuditLog, MaintenanceRequest, Order, Payment, Reservation, Room, Setting

LOGGER = get_logger(__name__)


class SettingIn(BaseModel):
    """A settings update payload."""

    value: str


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


def main():
    """Run the admin service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=ADMIN_SERVICE_PORT)


if __name__ == "__main__":
    main()
