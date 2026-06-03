"""Auth service (FastAPI, :8001) — login, refresh, logout, and identity.

Issues RS256 JWTs whose access tokens embed the caller's role and permission
codes, so other services authorise statelessly via :mod:`common.rbac`. Refresh
tokens are tracked by ``jti`` in Redis and rotated on every refresh.
"""

import uuid

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from common.config import get_settings
from common.constants import (
    AUTH_SERVICE_PORT,
    BIND_HOST,
    GUEST_EMAIL_DOMAIN,
    GUEST_LOGIN_PREFIX,
    GUEST_PASSWORD_LENGTH,
    GUEST_ROLE_NAME,
)
from common.db import get_session
from common.errors import AuthError, ForbiddenError, NotFoundError, ValidationError
from common.jwt_utils import create_access_token, create_refresh_token, decode_token, ensure_keys
from common.logging_config import get_logger
from common.passwords import generate_password, hash_password, verify_password
from common.rbac import get_current_claims, require_permission
from common.redis_client import get_redis
from common.rest import install_exception_handlers
from auth.models import Role, User

LOGGER = get_logger(__name__)
_REFRESH_PREFIX = "refresh:"


class LoginIn(BaseModel):
    """Login request body."""

    email: str
    password: str


class TokenIn(BaseModel):
    """A request carrying a refresh token (refresh / logout)."""

    refresh_token: str


class UserCreateIn(BaseModel):
    """Super-admin payload to create a user account."""

    email: str
    full_name: str
    password: str
    role: str  # role name, e.g. "technician"


class UserUpdateIn(BaseModel):
    """Super-admin payload to edit a user. Every field is optional (partial update)."""

    full_name: str | None = None
    role: str | None = None  # reassign role by name
    is_active: bool | None = None
    password: str | None = None  # reset password


class GuestProvisionIn(BaseModel):
    """Reception payload to provision a temporary guest account at check-in."""

    full_name: str
    room_no: int


app = FastAPI(title="HotelOS Auth Service")
install_exception_handlers(app)


@app.on_event("startup")
async def _startup():
    """Make sure the JWT signing keypair exists before serving requests."""
    ensure_keys()
    LOGGER.info("Auth service started")


# -- helpers ----------------------------------------------------------------
async def _user_by_email(session, email):
    return await session.scalar(select(User).where(User.email == email))


async def _user_by_id(session, subject):
    try:
        user_id = uuid.UUID(str(subject))
    except (ValueError, TypeError):
        return None
    return await session.scalar(select(User).where(User.id == user_id))


def _user_view(user, permissions):
    """Public-safe view of a user (no password hash)."""
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name,
        "role_label": user.role.label,
        "permissions": permissions,
    }


def _admin_user_view(user):
    """Management view of a user for the super-admin console (no password hash)."""
    return {
        "id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.name,
        "role_label": user.role.label,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat(),
        "updated_at": user.updated_at.isoformat(),
    }


async def _role_by_name(session, name):
    """Look up a role by its name, or raise a validation error."""
    role = await session.scalar(select(Role).where(Role.name == name))
    if role is None:
        raise ValidationError(f"Unknown role: {name}")
    return role


async def _issue_tokens(user):
    """Create an access+refresh pair and register the refresh jti in Redis."""
    permissions = user.permission_codes()
    access = create_access_token(user.id, user.email, user.role.name, permissions)
    refresh, jti, expires = create_refresh_token(user.id)
    await get_redis().set(_REFRESH_PREFIX + jti, str(user.id), exat=int(expires.timestamp()))
    return {
        "ok": True,
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "user": _user_view(user, permissions),
    }


# -- endpoints --------------------------------------------------------------
def _resolve_identifier(raw):
    """Map a login identifier to an email; a bare guest login gets the guest domain."""
    identifier = raw.strip().lower()
    if "@" not in identifier:
        return f"{identifier}@{GUEST_EMAIL_DOMAIN}"
    return identifier


@app.post("/auth/login")
async def login(body: LoginIn, session: AsyncSession = Depends(get_session)):
    """Authenticate by email/login + password and return a token pair.

    Staff log in with their email; guests log in with the short login printed on
    their receipt (e.g. ``room204``), which is resolved to the guest email.
    """
    user = await _user_by_email(session, _resolve_identifier(body.email))
    if user is None or not user.is_active or not verify_password(user.password_hash, body.password):
        raise AuthError("Invalid email or password.")
    LOGGER.info("Login: %s (%s)", user.email, user.role.name)
    return await _issue_tokens(user)


@app.post("/auth/refresh")
async def refresh(body: TokenIn, session: AsyncSession = Depends(get_session)):
    """Rotate a valid refresh token into a fresh access+refresh pair."""
    claims = decode_token(body.refresh_token)
    if claims.get("type") != "refresh":
        raise AuthError("A refresh token is required.")
    redis = get_redis()
    key = _REFRESH_PREFIX + claims.get("jti", "")
    if await redis.get(key) is None:
        raise AuthError("Refresh token is no longer valid.")
    await redis.delete(key)  # single-use: rotate
    user = await _user_by_id(session, claims.get("sub"))
    if user is None or not user.is_active:
        raise AuthError("User is no longer active.")
    return await _issue_tokens(user)


@app.post("/auth/logout")
async def logout(body: TokenIn):
    """Revoke a refresh token (best-effort; always succeeds)."""
    try:
        claims = decode_token(body.refresh_token)
        await get_redis().delete(_REFRESH_PREFIX + claims.get("jti", ""))
    except AuthError:
        pass
    return {"ok": True}


@app.get("/auth/me")
async def me(claims=Depends(get_current_claims), session: AsyncSession = Depends(get_session)):
    """Return the current user's profile and permissions."""
    user = await _user_by_id(session, claims.get("sub"))
    if user is None:
        raise NotFoundError("User not found.")
    return {"ok": True, "user": _user_view(user, user.permission_codes())}


# -- user management (super-admin) ------------------------------------------
# Reached through the gateway, so every mutation below is written to audit_logs
# automatically. Guarded by users:* — only the super-admin (wildcard) holds it;
# the manager role deliberately does not.
@app.get("/roles")
async def list_roles(
    _=Depends(require_permission("users:view")),
    session: AsyncSession = Depends(get_session),
):
    """List assignable roles (name + label) for the user-management UI."""
    roles = (await session.scalars(select(Role).order_by(Role.id))).all()
    return {"ok": True, "roles": [{"name": r.name, "label": r.label} for r in roles]}


@app.get("/users")
async def list_users(
    _=Depends(require_permission("users:view")),
    session: AsyncSession = Depends(get_session),
):
    """List every user account (management view)."""
    users = (await session.scalars(select(User).order_by(User.created_at))).all()
    return {"ok": True, "users": [_admin_user_view(u) for u in users]}


@app.post("/users")
async def create_user(
    body: UserCreateIn,
    _=Depends(require_permission("users:create")),
    session: AsyncSession = Depends(get_session),
):
    """Create a new user account and assign it a role."""
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise ValidationError("A valid email is required.")
    if len(body.password) < 8:
        raise ValidationError("Password must be at least 8 characters.")
    if await _user_by_email(session, email) is not None:
        raise ValidationError("Email is already in use.")
    role = await _role_by_name(session, body.role)
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password),
        role=role,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    LOGGER.info("User created: %s (%s)", user.email, role.name)
    return {"ok": True, "user": _admin_user_view(user)}


@app.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    body: UserUpdateIn,
    claims=Depends(require_permission("users:update")),
    session: AsyncSession = Depends(get_session),
):
    """Edit a user: rename, reassign role, activate/block, or reset password."""
    user = await _user_by_id(session, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    if str(user.id) == claims.get("sub") and body.is_active is False:
        raise ForbiddenError("You cannot block your own account.")
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.role is not None:
        user.role = await _role_by_name(session, body.role)
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None:
        if len(body.password) < 8:
            raise ValidationError("Password must be at least 8 characters.")
        user.password_hash = hash_password(body.password)
    await session.commit()
    await session.refresh(user)
    LOGGER.info("User updated: %s", user.email)
    return {"ok": True, "user": _admin_user_view(user)}


async def _set_active(session, claims, user_id, active):
    """Shared helper for the activate/block convenience endpoints."""
    user = await _user_by_id(session, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    if not active and str(user.id) == claims.get("sub"):
        raise ForbiddenError("You cannot block your own account.")
    user.is_active = active
    await session.commit()
    await session.refresh(user)
    LOGGER.info("User %s: %s", "activated" if active else "blocked", user.email)
    return {"ok": True, "user": _admin_user_view(user)}


@app.post("/users/{user_id}/activate")
async def activate_user(
    user_id: str,
    claims=Depends(require_permission("users:update")),
    session: AsyncSession = Depends(get_session),
):
    """Re-activate a blocked account."""
    return await _set_active(session, claims, user_id, True)


@app.post("/users/{user_id}/block")
async def block_user(
    user_id: str,
    claims=Depends(require_permission("users:update")),
    session: AsyncSession = Depends(get_session),
):
    """Block (deactivate) an account; the user can no longer log in."""
    return await _set_active(session, claims, user_id, False)


# -- temporary guest accounts (called by reception at check-in/out) ---------
async def _unique_guest_login(session, room_no):
    """Return a short, unique guest login for a room (e.g. room204 / room204-ab3k)."""
    base = f"{GUEST_LOGIN_PREFIX}{room_no}"
    candidate = base
    while await _user_by_email(session, f"{candidate}@{GUEST_EMAIL_DOMAIN}") is not None:
        candidate = f"{base}-{generate_password(4).lower()}"
    return candidate


@app.post("/auth/guest")
async def provision_guest(
    body: GuestProvisionIn,
    _=Depends(require_permission("frontdesk:create")),
    session: AsyncSession = Depends(get_session),
):
    """Create a temporary GUEST account for a stay; returns the one-time password.

    The plaintext password is returned exactly once (printed on the receipt) and
    is never stored — only its Argon2 hash is persisted.
    """
    role = await _role_by_name(session, GUEST_ROLE_NAME)
    login_name = await _unique_guest_login(session, body.room_no)
    password = generate_password(GUEST_PASSWORD_LENGTH)
    user = User(
        email=f"{login_name}@{GUEST_EMAIL_DOMAIN}",
        full_name=body.full_name.strip(),
        password_hash=hash_password(password),
        role=role,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    LOGGER.info("Guest account provisioned: %s (room %s)", login_name, body.room_no)
    return {"ok": True, "user_id": str(user.id), "login": login_name, "password": password}


@app.post("/auth/guest/{user_id}/deactivate")
async def deactivate_guest(
    user_id: str,
    _=Depends(require_permission("frontdesk:update")),
    session: AsyncSession = Depends(get_session),
):
    """Deactivate a guest account at check-out (idempotent)."""
    user = await _user_by_id(session, user_id)
    if user is None:
        raise NotFoundError("Guest account not found.")
    user.is_active = False
    await session.commit()
    LOGGER.info("Guest account deactivated: %s", user.email)
    return {"ok": True, "user_id": str(user.id), "is_active": False}


@app.get("/health")
async def health():
    """Liveness probe."""
    return {"status": "ok", "service": "auth"}


def main():
    """Run the auth service with Uvicorn."""
    get_settings()  # fail fast if config is broken
    uvicorn.run(app, host=BIND_HOST, port=AUTH_SERVICE_PORT)


if __name__ == "__main__":
    main()
