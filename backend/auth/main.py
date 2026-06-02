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
from common.constants import AUTH_SERVICE_PORT, BIND_HOST
from common.db import get_session
from common.errors import AuthError, NotFoundError
from common.jwt_utils import create_access_token, create_refresh_token, decode_token, ensure_keys
from common.logging_config import get_logger
from common.passwords import verify_password
from common.rbac import get_current_claims
from common.redis_client import get_redis
from common.rest import install_exception_handlers
from auth.models import User

LOGGER = get_logger(__name__)
_REFRESH_PREFIX = "refresh:"


class LoginIn(BaseModel):
    """Login request body."""

    email: str
    password: str


class TokenIn(BaseModel):
    """A request carrying a refresh token (refresh / logout)."""

    refresh_token: str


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
@app.post("/auth/login")
async def login(body: LoginIn, session: AsyncSession = Depends(get_session)):
    """Authenticate by email + password and return a token pair."""
    user = await _user_by_email(session, body.email.strip().lower())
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
