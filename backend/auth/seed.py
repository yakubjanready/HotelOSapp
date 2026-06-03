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

# Append-only modules: staff-completed work logs and uploaded photos are
# immutable evidence, so only ``view`` and ``create`` codes ever exist for them.
# ``update``/``delete`` are additionally hard-denied in :mod:`common.rbac`.
APPEND_ONLY_ACTIONS = ("view", "create")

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
    "photos",
    "work_logs",
    "attendance",
    "warnings",
)

# A module's grantable actions (defaults to every action).
MODULE_ACTIONS = {
    "photos": APPEND_ONLY_ACTIONS,
    "work_logs": APPEND_ONLY_ACTIONS,
}


def _actions_for(module):
    """Return the grantable actions for a module (append-only modules are limited)."""
    return MODULE_ACTIONS.get(module, ACTIONS)


def _all(module):
    """Return every grantable action code for a module (e.g. housekeeping:view…delete)."""
    return [f"{module}:{action}" for action in _actions_for(module)]


# Read-only ``module:view`` codes a monitoring role (manager) is granted across
# the operational surface — enough to observe everything, mutate nothing.
_MONITOR_VIEWS = [
    f"{module}:view"
    for module in (
        "reservations",
        "frontdesk",
        "billing",
        "housekeeping",
        "roomservice",
        "menu",
        "maintenance",
        "concierge",
        "notifications",
        "messaging",
        "video",
        "photos",
        "work_logs",
    )
]

# Append-only evidence rights granted to hands-on staff: they may view and add
# work logs / photos, but never edit or remove them.
_STAFF_EVIDENCE = ["photos:view", "photos:create", "work_logs:view", "work_logs:create"]


# (name, label, is_superuser, [permission codes])
ROLES = [
    ("super_admin", "Super Admin", True, []),
    (
        # Manager: oversight only — reports, statistics, monitoring, and the
        # ability to raise a warning/alert (notifications:create). Carries NO
        # operational create/update/delete and NO users:* (that is super-admin
        # only). Staff work logs and photos are view-only (immutability).
        "general_manager",
        "General Manager",
        False,
        _MONITOR_VIEWS
        + ["dashboard:view", "reports:view", "audit:view"]
        + ["notifications:create"]  # warning/alert channel ("ogohlantirish")
        + ["attendance:view", "warnings:create", "warnings:view"],  # team oversight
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
        _all("housekeeping") + ["dashboard:view"] + _STAFF_EVIDENCE,
    ),
    (
        "housekeeper",
        "Housekeeper",
        False,
        ["housekeeping:view", "housekeeping:update"] + _STAFF_EVIDENCE,
    ),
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
        ]
        + _STAFF_EVIDENCE,
    ),
    (
        "maintenance_supervisor",
        "Maintenance Supervisor",
        False,
        _all("maintenance") + ["dashboard:view"] + _STAFF_EVIDENCE,
    ),
    (
        "technician",
        "Technician",
        False,
        ["maintenance:view", "maintenance:update"] + _STAFF_EVIDENCE,
    ),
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
            "menu:view",
            "roomservice:create",
            "concierge:create",
            "billing:view",
            "billing:create",  # pay own folio from the guest portal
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
    # --- Worker bench: a realistic crew so assignment/rotation has bodies. ---
    # Housekeeping cleaners (3 total with cleaner@ above).
    ("cleaner2@hotelos.dev", "Cleaner — Bahodir", "Cleaner2!2026", "housekeeper"),
    ("cleaner3@hotelos.dev", "Cleaner — Dilnoza", "Cleaner3!2026", "housekeeper"),
    # Maintenance technicians (3 total with technician@ above).
    ("technician2@hotelos.dev", "Technician — Sardor", "Tech2!2026", "technician"),
    ("technician3@hotelos.dev", "Technician — Jasur", "Tech3!2026", "technician"),
    # Kitchen / room-service staff (3 total with roomservice@ above).
    ("kitchen@hotelos.dev", "Kitchen Staff — Aziza", "Kitchen!2026", "room_service"),
    ("kitchen2@hotelos.dev", "Kitchen Staff — Rustam", "Kitchen2!2026", "room_service"),
]


async def _seed_permissions(session):
    """Insert every module:action permission that does not exist yet."""
    existing = {p.code: p for p in (await session.scalars(select(Permission))).all()}
    for module in MODULES:
        for action in _actions_for(module):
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
        # Every staff role (not guests, not the wildcard super-admin) can clock in/out.
        effective = list(codes)
        if not is_superuser and name != "guest":
            effective.append("attendance:create")
        role.permissions = [perms[c] for c in dict.fromkeys(effective)]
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
