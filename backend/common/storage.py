"""Object storage for HotelOS media (photo evidence).

Two interchangeable backends behind one tiny interface (``put`` / ``get`` /
``exists``):

* :class:`MinioStorage` — S3-compatible MinIO (the production-style path).
* :class:`LocalStorage` — a plain directory on a Docker volume.

:func:`get_storage` builds the configured backend once. If MinIO is selected
but unreachable (no container, wrong key, still booting), it retries briefly and
then **falls back to local filesystem storage** — the same mock-fallback
principle the rest of HotelOS uses, so the stack runs with zero real keys.

Content bytes are opaque here; the caller persists the content type in the
``media_assets`` row and uses it when serving. Storage is append-only by policy:
there is intentionally no ``delete`` method.
"""

import io
import os
import threading
import time

from common.config import get_settings
from common.logging_config import get_logger

LOGGER = get_logger(__name__)

_MINIO_CONNECT_ATTEMPTS = 10
_MINIO_RETRY_SECONDS = 1.5


class LocalStorage:
    """Filesystem-backed storage rooted at a base directory (a Docker volume)."""

    backend = "local"

    def __init__(self, base_dir):
        self._base = base_dir
        os.makedirs(self._base, exist_ok=True)

    def _path(self, key):
        """Resolve an object key to a safe absolute path under the base dir."""
        safe = key.replace("..", "").lstrip("/")
        full = os.path.join(self._base, safe)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def put(self, key, data, content_type):
        """Write ``data`` at ``key`` (content type is ignored on disk)."""
        with open(self._path(key), "wb") as handle:
            handle.write(data)
        return key

    def get(self, key):
        """Return the bytes stored at ``key``."""
        with open(self._path(key), "rb") as handle:
            return handle.read()

    def exists(self, key):
        """Return whether an object exists at ``key``."""
        return os.path.exists(self._path(key))


class MinioStorage:
    """S3-compatible storage backed by MinIO; creates the bucket if missing."""

    backend = "minio"

    def __init__(self, settings):
        from minio import Minio  # imported lazily so local-only runs need no dep

        self._bucket = settings.minio_bucket
        self._client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)

    def put(self, key, data, content_type):
        """Upload ``data`` to ``key`` with the given content type."""
        self._client.put_object(
            self._bucket, key, io.BytesIO(data), length=len(data), content_type=content_type
        )
        return key

    def get(self, key):
        """Download and return the bytes stored at ``key``."""
        response = self._client.get_object(self._bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def exists(self, key):
        """Return whether an object exists at ``key``."""
        from minio.error import S3Error

        try:
            self._client.stat_object(self._bucket, key)
            return True
        except S3Error:
            return False


_storage = None
_lock = threading.Lock()


def _build_minio(settings):
    """Try to connect to MinIO, retrying briefly while the container boots."""
    last_error = None
    for attempt in range(1, _MINIO_CONNECT_ATTEMPTS + 1):
        try:
            storage = MinioStorage(settings)
            LOGGER.info(
                "Media storage: MinIO bucket '%s' at %s",
                settings.minio_bucket,
                settings.minio_endpoint,
            )
            return storage
        except Exception as error:  # noqa: BLE001 — any failure means "not ready yet"
            last_error = error
            time.sleep(_MINIO_RETRY_SECONDS)
    LOGGER.warning("MinIO unavailable after retries (%s); using local filesystem", last_error)
    return None


def _build():
    """Construct the configured storage backend, falling back to local."""
    settings = get_settings()
    if settings.media_backend == "minio":
        storage = _build_minio(settings)
        if storage is not None:
            return storage
    storage = LocalStorage(settings.media_local_dir)
    LOGGER.info("Media storage: local filesystem at %s", settings.media_local_dir)
    return storage


def get_storage():
    """Return the process-wide storage backend (built once, thread-safe)."""
    global _storage
    if _storage is None:
        with _lock:
            if _storage is None:
                _storage = _build()
    return _storage
