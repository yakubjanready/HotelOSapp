"""Idempotent seed for the Auth service: permissions, roles, and test users.

Run once after migrations:  ``python -m auth.seed``
Re-running is safe — existing rows are left untouched and links are reconciled.
"""

import asyncio

from sqlalchemy import select

from common.db import SessionFactory
from common.logging_config import get_logger
from common.passwords import hash_password
from auth.models import Permission, Role, User

LOGGER = get_logger(__name__)

ACTIONS = ("view", "create", "update", "delete")
MODULES = (
    "users",
    "settings",
    "integrations",
    "audit",
    "reservations",
    "frontdesk",
    "billing",
    "housekeeping",
    "roomservice",
    "menu",
    "maintenance",
    "concierge",
    "notifications",
    "dashboard",
    "reports",
    "video",
    "messaging",
)


def _all(module):
    """Return every action code for a module (e.g. reservations:view…delete)."""
    return [f"{module}:{action}" for action in ACTIONS]


# (name, label, is_superuser, [permission codes])
ROLES = [
    ("super_admin", "Super Admin", True, []),
    (
        "general_manager",
        "General Manager",
        False,
        _all("reservations")
        + _all("frontdesk")
        + _all("billing")
        + _all("housekeeping")
        + _all("roomservice")
        + _all("menu")
        + _all("maintenance")
        + _all("concierge")
        + _all("notifications")
        + _all("messaging")
        + _all("video")
        + ["dashboard:view", "reports:view", "audit:view"],
    ),
    (
        "receptionist",
        "Receptionist",
        False,
        [
            "reservations:view",
            "reservations:create",
            "reservations:update",
            "frontdesk:view",
            "frontdesk:create",
            "frontdesk:update",
            "billing:view",
            "billing:create",
            "concierge:create",
            "notifications:view",
            "dashboard:view",
            "video:view",
            "video:create",
            "messaging:view",
            "messaging:create",
        ],
    ),
    (
        "housekeeping_supervisor",
        "Housekeeping Supervisor",
        False,
        _all("housekeeping") + ["dashboard:view"],
    ),
    ("housekeeper", "Housekeeper", False, ["housekeeping:view", "housekeeping:update"]),
    (
        "room_service",
        "Room Service",
        False,
        [
            "roomservice:view",
            "roomservice:create",
            "roomservice:update",
            "menu:view",
            "dashboard:view",
        ],
    ),
    (
        "maintenance_supervisor",
        "Maintenance Supervisor",
        False,
        _all("maintenance") + ["dashboard:view"],
    ),
    ("technician", "Technician", False, ["maintenance:view", "maintenance:update"]),
    (
        "concierge",
        "Concierge",
        False,
        [
            "concierge:view",
            "concierge:create",
            "concierge:update",
            "video:view",
            "video:create",
            "messaging:view",
            "messaging:create",
            "notifications:view",
            "dashboard:view",
        ],
    ),
    (
        "guest",
        "Guest",
        False,
        [
            "reservations:view",
            "reservations:create",
            "roomservice:create",
            "concierge:create",
            "billing:view",
            "video:create",
            "messaging:view",
            "messaging:create",
        ],
    ),
]

# (email, full_name, password, role_name) — DEMO credentials only.
USERS = [
    ("superadmin@hotelos.dev", "Super Admin", "Admin!2026", "super_admin"),
    ("manager@hotelos.dev", "General Manager", "Manager!2026", "general_manager"),
    ("reception@hotelos.dev", "Reception Desk", "Reception!2026", "receptionist"),
    (
        "housekeeping@hotelos.dev",
        "Housekeeping Supervisor",
        "House!2026",
        "housekeeping_supervisor",
    ),
    ("cleaner@hotelos.dev", "Room Cleaner", "Cleaner!2026", "housekeeper"),
    ("roomservice@hotelos.dev", "Room Service", "Service!2026", "room_service"),
    ("maintenance@hotelos.dev", "Maintenance Supervisor", "Maint!2026", "maintenance_supervisor"),
    ("technician@hotelos.dev", "Field Technician", "Tech!2026", "technician"),
    ("concierge@hotelos.dev", "Concierge", "Concierge!2026", "concierge"),
    ("guest@hotelos.dev", "Hotel Guest", "Guest!2026", "guest"),
]


async def _seed_permissions(session):
    """Insert every module:action permission that does not exist yet."""
    existing = {p.code: p for p in (await session.scalars(select(Permission))).all()}
    for module in MODULES:
        for action in ACTIONS:
            code = f"{module}:{action}"
            if code not in existing:
                session.add(Permission(code=code, module=module, action=action))
    await session.flush()


async def _seed_roles(session):
    """Create/refresh roles and reconcile their permission links."""
    perms = {p.code: p for p in (await session.scalars(select(Permission))).all()}
    existing = {r.name: r for r in (await session.scalars(select(Role))).all()}
    for name, label, is_superuser, codes in ROLES:
        role = existing.get(name)
        if role is None:
            role = Role(name=name, label=label, is_superuser=is_superuser)
            session.add(role)
        role.label = label
        role.is_superuser = is_superuser
        role.permissions = [perms[c] for c in codes]
    await session.flush()


async def _seed_users(session):
    """Insert the demo users if their email is not already present."""
    roles = {r.name: r for r in (await session.scalars(select(Role))).all()}
    existing = {u.email for u in (await session.scalars(select(User))).all()}
    created = 0
    for email, full_name, password, role_name in USERS:
        if email in existing:
            continue
        session.add(
            User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role=roles[role_name],
            )
        )
        created += 1
    await session.flush()
    return created


async def seed():
    """Seed permissions, roles, and users in one transaction."""
    async with SessionFactory() as session:
        await _seed_permissions(session)
        await _seed_roles(session)
        created = await _seed_users(session)
        await session.commit()
    LOGGER.info("Seed complete: %d roles, %d users (%d new)", len(ROLES), len(USERS), created)


if __name__ == "__main__":
    asyncio.run(seed())
