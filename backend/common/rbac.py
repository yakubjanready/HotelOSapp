"""Stateless RBAC dependencies for HotelOS FastAPI services.

Permissions are embedded as claims in the access token at login, so any service
can authorise a request by verifying the token's signature (public key) and
checking the claim — no call to the Auth service or its tables is needed
(ownership principle). Super-admins carry the wildcard ``*:*``.

Usage::

    @app.post("/rooms")
    def create_room(claims=Depends(require_permission("rooms:create"))):
        ...
"""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from common.errors import AuthError, ForbiddenError
from common.jwt_utils import decode_token

WILDCARD = "*:*"
_bearer = HTTPBearer(auto_error=False)

# Immutability: records of work a staff member completed and the photos they
# uploaded are append-only evidence. No role — not even a super-admin holding
# the wildcard — may update or delete them. These codes are therefore never
# granted in the permissions table AND are hard-denied here (defense in depth),
# so the guarantee holds even if a role were ever mis-seeded with one.
IMMUTABLE_CODES = frozenset(
    {
        "photos:update",
        "photos:delete",
        "work_logs:update",
        "work_logs:delete",
    }
)


def get_current_claims(credentials: HTTPAuthorizationCredentials = Depends(_bearer)):
    """Verify the bearer access token and return its claims, or raise AuthError."""
    if credentials is None:
        raise AuthError("Missing bearer token.")
    claims = decode_token(credentials.credentials)
    if claims.get("type") != "access":
        raise AuthError("An access token is required.")
    return claims


def require_permission(code):
    """Return a dependency that allows the request only if the caller has ``code``."""

    def dependency(claims=Depends(get_current_claims)):
        if code in IMMUTABLE_CODES:
            # Append-only resource: deny everyone, including the wildcard.
            raise ForbiddenError(f"Immutable resource: {code} is not permitted for any role")
        permissions = claims.get("perms", [])
        if WILDCARD in permissions or code in permissions:
            return claims
        raise ForbiddenError(f"Permission denied: {code}")

    return dependency
