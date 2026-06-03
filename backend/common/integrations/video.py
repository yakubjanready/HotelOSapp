"""LiveKit access-token generation (self-hosted, no SDK required).

A LiveKit access token is a JWT (HS256) signed with the API secret, carrying a
``video`` grant. We hand-craft it with PyJWT so no extra dependency is needed.
LiveKit runs as a self-hosted container, so this works with the dev key/secret
out of the box.
"""

import datetime as dt

import jwt

from common.config import get_settings

_TOKEN_TTL = dt.timedelta(hours=2)


def create_livekit_token(identity, name, room):
    """Return a LiveKit JWT granting ``identity`` join/publish access to ``room``."""
    settings = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    claims = {
        "iss": settings.livekit_api_key,
        "sub": identity,
        "name": name,
        "nbf": int(now.timestamp()),
        "exp": int((now + _TOKEN_TTL).timestamp()),
        "video": {
            "room": room,
            "roomJoin": True,
            "canPublish": True,
            "canSubscribe": True,
        },
    }
    return jwt.encode(claims, settings.livekit_api_secret, algorithm="HS256")


def livekit_ws_url():
    """Return the browser-facing LiveKit WebSocket URL."""
    return get_settings().livekit_ws_url
