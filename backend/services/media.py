"""Media service for HotelOS — immutable photo evidence upload/serve.

Staff (housekeepers, technicians, room service) upload a photo as proof of work
via ``POST /media`` (multipart, images only, validated by type/extension/magic
bytes and capped in size). Records live in ``media_assets``; bytes live in the
storage backend (MinIO bucket or a local volume — see :mod:`common.storage`).

Photos are **append-only**: there is no delete endpoint, and ``photos:delete``
is hard-denied for every role in :mod:`common.rbac`. Run it with::

    python -m services.media   # postgres (+ optionally minio) must be running
"""

import uuid

import uvicorn
from fastapi import Depends, FastAPI, File, Form, UploadFile
from fastapi.responses import Response

from common.constants import (
    BIND_HOST,
    MEDIA_ALLOWED_TYPES,
    MEDIA_DEFAULT_KIND,
    MEDIA_MAGIC,
    MEDIA_MAX_BYTES,
    MEDIA_SERVICE_PORT,
)
from common.db_sync import SessionLocal
from common.errors import NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.storage import get_storage
from domain.models import MediaAsset

LOGGER = get_logger(__name__)


def _is_webp(data):
    """Return whether ``data`` carries the RIFF/WEBP signature."""
    return len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WEBP"


def _validate(content_type, data):
    """Reject anything that is not a non-empty, in-size, real image of its type."""
    if content_type not in MEDIA_ALLOWED_TYPES:
        raise ValidationError("Only image uploads are allowed (jpeg, png, webp, gif).")
    if not data:
        raise ValidationError("Uploaded file is empty.")
    if len(data) > MEDIA_MAX_BYTES:
        raise ValidationError(f"File exceeds the {MEDIA_MAX_BYTES // (1024 * 1024)} MiB limit.")
    if content_type == "image/webp":
        if not _is_webp(data):
            raise ValidationError("File content does not match a WEBP image.")
        return
    if not any(data.startswith(sig) for sig in MEDIA_MAGIC[content_type]):
        raise ValidationError("File content does not match the declared image type.")


class MediaService:
    """Validates, stores, and serves immutable photo evidence."""

    def __init__(self):
        self._storage = get_storage()

    def save(self, owner_id, kind, content_type, data):
        """Validate and persist one photo; return its record fields."""
        _validate(content_type, data)
        media_id = uuid.uuid4()
        extension = MEDIA_ALLOWED_TYPES[content_type]
        object_key = f"photos/{media_id}.{extension}"
        self._storage.put(object_key, data, content_type)
        with SessionLocal() as session:
            asset = MediaAsset(
                id=media_id,
                owner_id=owner_id,
                kind=(kind or MEDIA_DEFAULT_KIND)[:40],
                content_type=content_type,
                byte_size=len(data),
                object_key=object_key,
            )
            session.add(asset)
            session.commit()
        LOGGER.info("Media stored: %s (%s, %d bytes) by %s", media_id, kind, len(data), owner_id)
        return {"media_id": str(media_id), "url": f"/media/{media_id}"}

    def load(self, media_id):
        """Return ``(content_type, bytes)`` for a stored photo, or raise NotFound."""
        try:
            key = uuid.UUID(str(media_id))
        except (ValueError, TypeError):
            raise NotFoundError("Media not found.")
        with SessionLocal() as session:
            asset = session.get(MediaAsset, key)
            if asset is None:
                raise NotFoundError("Media not found.")
            content_type, object_key = asset.content_type, asset.object_key
        return content_type, self._storage.get(object_key)


app = FastAPI(title="HotelOS Media Service")
service = MediaService()
install_exception_handlers(app)


@app.post("/media")
async def upload(
    file: UploadFile = File(...),
    kind: str = Form(MEDIA_DEFAULT_KIND),
    claims=Depends(require_permission("photos:create")),
):
    """Upload an image as task evidence (staff only). Returns its id and URL."""
    data = await file.read()
    owner_id = claims.get("sub") or "unknown"
    return {"ok": True, **service.save(owner_id, kind, file.content_type, data)}


@app.get("/media/{media_id}")
def view(media_id: str, _=Depends(require_permission("photos:view"))):
    """Serve a stored photo (admin/manager/super-admin and uploading staff)."""
    content_type, data = service.load(media_id)
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )


@app.get("/health")
def health():
    """Liveness probe."""
    return {"status": "ok", "service": "media", "backend": service._storage.backend}


def main():
    """Run the media service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=MEDIA_SERVICE_PORT)


if __name__ == "__main__":
    main()
