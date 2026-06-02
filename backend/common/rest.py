"""Shared FastAPI error handling for HotelOS services.

:func:`install_exception_handlers` registers global handlers so that **no**
endpoint can ever leak a raw exception or stack trace to a client:

* a known :class:`~common.errors.HotelOSError` becomes a safe JSON body with an
  appropriate HTTP status code;
* a request that fails schema validation becomes a uniform 400;
* any other (unexpected) exception becomes a generic 500, with the full error
  logged internally only.

Every service calls this once on its app::

    from common.rest import install_exception_handlers
    install_exception_handlers(app)
"""

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from common.errors import (
    AuthError,
    ForbiddenError,
    HotelOSError,
    NotFoundError,
    RoomNotAvailableError,
    SAFE_GENERIC_MESSAGE,
    ValidationError,
)
from common.logging_config import get_logger

LOGGER = get_logger(__name__)

# HotelOS error -> HTTP status code. Anything unlisted defaults to 400.
ERROR_STATUS = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    AuthError: status.HTTP_401_UNAUTHORIZED,
    ForbiddenError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    RoomNotAvailableError: status.HTTP_409_CONFLICT,
}


def _safe_json(code, message):
    """Build a uniform safe JSON error response."""
    return JSONResponse(status_code=code, content={"ok": False, "error": message})


def install_exception_handlers(app):
    """Register safe global exception handlers on a FastAPI app."""

    @app.exception_handler(HotelOSError)
    def _on_hotelos_error(request: Request, error: HotelOSError):
        """Known domain errors: safe message + mapped status code."""
        code = ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST)
        LOGGER.warning("%s on %s: %s", type(error).__name__, request.url.path, error)
        return _safe_json(code, str(error))

    @app.exception_handler(RequestValidationError)
    def _on_request_validation(request: Request, error: RequestValidationError):
        """Malformed request payloads: uniform 400 without echoing internals."""
        LOGGER.warning("Request validation failed on %s", request.url.path)
        return _safe_json(status.HTTP_400_BAD_REQUEST, "Invalid request payload.")

    @app.exception_handler(Exception)
    def _on_unexpected(request: Request, error: Exception):
        """Anything else: log the full trace internally, return a generic 500."""
        LOGGER.exception("Unhandled error on %s", request.url.path)
        return _safe_json(status.HTTP_500_INTERNAL_SERVER_ERROR, SAFE_GENERIC_MESSAGE)
