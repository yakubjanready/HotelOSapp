"""Video call service for HotelOS — LiveKit rooms + tokens.

Owns ``video_sessions``. A caller requests a call to a target role; the service
creates/locates a LiveKit room, issues a LiveKit access token, records the
session, and publishes ``video.call_requested`` so the target sees the incoming
call. The target joins the same room via ``/video/token``. Run it with::

    python -m services.video   # broker + postgres + livekit must be running
"""

import datetime as dt

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    TOPIC_VIDEO_CALL_ENDED,
    TOPIC_VIDEO_CALL_REQUESTED,
    VIDEO_SERVICE_PORT,
)
from common.db_sync import SessionLocal
from common.integrations.video import create_livekit_token, livekit_ws_url
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from domain.models import VideoSession

LOGGER = get_logger(__name__)


class CallIn(BaseModel):
    """Start a call to a target role (e.g. concierge / receptionist)."""

    target_role: str = "concierge"


class RoomIn(BaseModel):
    """Reference an existing room (join / end)."""

    room: str


def _identity(claims):
    return claims.get("email") or claims.get("sub") or "guest"


class VideoService:
    """Issues LiveKit tokens and tracks video sessions."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker (this service publishes video events)."""
        self._broker.connect()
        LOGGER.info("Video service connected to broker")

    def start_call(self, claims, target_role):
        """Create/find a room, record the session, and announce the call."""
        name = _identity(claims)
        room = f"call-{(claims.get('sub') or 'anon')[:8]}-{target_role}"
        with SessionLocal() as session:
            existing = session.scalar(
                select(VideoSession).where(
                    VideoSession.room == room, VideoSession.status == "active"
                )
            )
            if existing is None:
                session.add(VideoSession(room=room, caller=name, target_role=target_role))
                session.commit()
        self._broker.publish(
            TOPIC_VIDEO_CALL_REQUESTED,
            {"room": room, "caller_name": name, "target_role": target_role},
        )
        LOGGER.info("Video call %s -> %s in room %s", name, target_role, room)
        return self._join_payload(room, name)

    def join(self, claims, room):
        """Issue a token for the current user to join an existing room."""
        return self._join_payload(room, _identity(claims))

    def end_call(self, room):
        """Mark the active session ended and announce it."""
        with SessionLocal() as session:
            sessions = session.scalars(
                select(VideoSession).where(
                    VideoSession.room == room, VideoSession.status == "active"
                )
            ).all()
            for sess in sessions:
                sess.status = "ended"
                sess.ended_at = dt.datetime.now(dt.timezone.utc)
            session.commit()
        self._broker.publish(TOPIC_VIDEO_CALL_ENDED, {"room": room})
        return {"room": room, "status": "ended"}

    def _join_payload(self, room, identity):
        return {
            "room": room,
            "ws_url": livekit_ws_url(),
            "token": create_livekit_token(identity, identity, room),
            "identity": identity,
        }


app = FastAPI(title="HotelOS Video Service")
service = VideoService()
install_exception_handlers(app)


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


@app.post("/video/call")
def call(body: CallIn, claims=Depends(require_permission("video:create"))):
    """Start a video call to a target role; returns a LiveKit room + token."""
    return {"ok": True, **service.start_call(claims, body.target_role)}


@app.post("/video/token")
def token(body: RoomIn, claims=Depends(require_permission("video:create"))):
    """Get a token to join an existing room (the target accepting a call)."""
    return {"ok": True, **service.join(claims, body.room)}


@app.post("/video/end")
def end(body: RoomIn, _=Depends(require_permission("video:create"))):
    """End a video session."""
    return {"ok": True, **service.end_call(body.room)}


def main():
    """Run the video service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=VIDEO_SERVICE_PORT)


if __name__ == "__main__":
    main()
