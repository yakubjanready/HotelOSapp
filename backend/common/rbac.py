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
        permissions = claims.get("perms", [])
        if WILDCARD in permissions or code in permissions:
            return claims
        raise ForbiddenError(f"Permission denied: {code}")

    return dependency
