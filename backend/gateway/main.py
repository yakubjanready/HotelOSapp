"""API Gateway (FastAPI, :8080) — authenticates and reverse-proxies requests.

Routing is by first path segment:

    /auth/*          -> auth service          (login/refresh are public)
    /reception/*     -> reception service     (prefix stripped)
    /housekeeping/*  -> housekeeping service
    /roomservice/*   -> room-service
    /maintenance/*   -> maintenance service

Every non-public route requires a valid RS256 access token (verified with the
shared public key — no call to Auth). The verified identity is forwarded to the
upstream as ``X-User-*`` headers, and the original ``Authorization`` header is
preserved so services can re-verify (defense in depth).
"""

import asyncio

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from common.constants import API_GATEWAY_PORT, BIND_HOST
from common.db import SessionFactory
from common.errors import AuthError, NotFoundError
from common.jwt_utils import decode_token
from common.logging_config import get_logger
from common.rest import install_exception_handlers
from domain.models import AuditLog

LOGGER = get_logger(__name__)

# first path segment -> (upstream base URL, strip the segment before proxying?)
ROUTES = {
    "auth": ("http://auth:8001", False),
    "users": ("http://auth:8001", False),  # super-admin user management (auth-owned)
    "roles": ("http://auth:8001", False),  # assignable roles for the user console
    "reception": ("http://reception:9001", True),
    "housekeeping": ("http://housekeeping:9002", True),
    "roomservice": ("http://room-service:9003", True),
    "maintenance": ("http://maintenance:9006", True),
    "billing": ("http://billing:9004", True),
    "concierge": ("http://concierge:9200", True),
    "reports": ("http://admin:9300", False),
    "audit": ("http://admin:9300", False),
    "settings": ("http://admin:9300", False),
    "shifts": ("http://admin:9300", False),
    "leaderboard": ("http://admin:9300", False),
    "warnings": ("http://admin:9300", False),
    "staff": ("http://admin:9300", False),
    "video": ("http://video:9100", False),
    "media": ("http://media:9400", False),
}

# Mutating methods are recorded in the audit log (read methods are not).
_MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

# Gateway paths reachable without a token.
PUBLIC_PATHS = {"/auth/login", "/auth/refresh", "/auth/logout"}

# Hop-by-hop headers that must not be copied between client and upstream.
_HOP_BY_HOP = {"host", "content-length", "transfer-encoding", "connection", "keep-alive"}
_PROXY_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]

app = FastAPI(title="HotelOS API Gateway")
install_exception_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev: tighten to the frontend origin in production
    allow_methods=["*"],
    allow_headers=["*"],
)

_client: httpx.AsyncClient | None = None


@app.on_event("startup")
async def _startup():
    """Open a shared async HTTP client for upstream calls."""
    global _client
    _client = httpx.AsyncClient(timeout=15.0)
    LOGGER.info("API gateway started")


@app.on_event("shutdown")
async def _shutdown():
    if _client is not None:
        await _client.aclose()


@app.get("/health")
async def health():
    """Liveness probe (defined before the catch-all so it is never proxied)."""
    return {"status": "ok", "service": "gateway"}


def _authenticate(request):
    """Verify the bearer access token and return its claims, or raise AuthError."""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise AuthError("Missing bearer token.")
    claims = decode_token(header[7:])
    if claims.get("type") != "access":
        raise AuthError("An access token is required.")
    return claims


def _upstream_path(full_path, prefix, strip):
    """Compute the path the upstream service should see."""
    if not strip:
        return "/" + full_path
    sub = full_path[len(prefix) :]
    return sub if sub.startswith("/") else "/" + sub


def _forward_headers(request, claims):
    """Copy client headers (minus hop-by-hop) and attach the verified identity."""
    headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP_BY_HOP}
    if claims is not None:
        headers["X-User-Id"] = claims.get("sub", "")
        headers["X-User-Role"] = claims.get("role", "")
        headers["X-User-Perms"] = ",".join(claims.get("perms", []))
    return headers


async def _record_audit(claims, method, path, status):
    """Persist an audit entry for a mutating request (fire-and-forget)."""
    try:
        async with SessionFactory() as session:
            session.add(
                AuditLog(
                    user_id=claims.get("sub"),
                    user_role=claims.get("role"),
                    action=method,
                    path=path[:200],
                    status_code=status,
                )
            )
            await session.commit()
    except Exception:  # auditing must never break the request path
        LOGGER.exception("Failed to write audit log")


@app.api_route("/{full_path:path}", methods=_PROXY_METHODS)
async def proxy(full_path: str, request: Request):
    """Authenticate (unless public) and reverse-proxy to the owning service."""
    prefix = full_path.split("/", 1)[0]
    route = ROUTES.get(prefix)
    if route is None:
        raise NotFoundError(f"No route for /{full_path}")
    base, strip = route
    claims = None if ("/" + full_path) in PUBLIC_PATHS else _authenticate(request)
    url = base + _upstream_path(full_path, prefix, strip)
    body = await request.body()
    upstream = await _client.request(
        request.method,
        url,
        params=request.query_params,
        content=body,
        headers=_forward_headers(request, claims),
    )
    if claims is not None and request.method in _MUTATING:
        asyncio.create_task(
            _record_audit(claims, request.method, "/" + full_path, upstream.status_code)
        )
    response_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in _HOP_BY_HOP}
    return Response(
        content=upstream.content, status_code=upstream.status_code, headers=response_headers
    )


def main():
    """Run the API gateway with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=API_GATEWAY_PORT)


if __name__ == "__main__":
    main()
