"""Custom exception types and a safe error-handling boundary for HotelOS.

The exception hierarchy lets callers catch a single base (:class:`HotelOSError`)
or react to specific failures. :func:`safe_handler` is the trust boundary: it
logs the *full* error internally but lets only a short, safe message escape to
the caller, so raw stack traces never reach an external user or the dashboard.

Example::

    from common.errors import safe_handler, NotFoundError

    @safe_handler
    def get_room(room_no, inventory):
        if room_no not in inventory:
            raise NotFoundError(f"No such room: {room_no}")
        return inventory[room_no]

    get_room(999, {})        # -> {"ok": False, "error": "No such room: 999"}
    get_room(101, {101: ...})  # -> {"ok": True, "data": <room>}
"""

import functools

from common.logging_config import get_logger

LOGGER = get_logger(__name__)

# Message returned for unexpected (non-HotelOSError) failures. It deliberately
# reveals nothing about the internal cause.
SAFE_GENERIC_MESSAGE = "An internal error occurred. Please try again later."


class HotelOSError(Exception):
    """Base class for every expected HotelOS error.

    Messages on this class and its subclasses are considered safe to show to
    callers, because the application author wrote them.
    """


class ValidationError(HotelOSError):
    """Raised when user-supplied input fails validation."""


class RoomNotAvailableError(HotelOSError):
    """Raised when a requested room cannot be booked or assigned."""


class AuthError(HotelOSError):
    """Raised when authentication fails (missing/invalid/expired credentials)."""


class ForbiddenError(HotelOSError):
    """Raised when an authenticated user lacks the required permission."""


class NotFoundError(HotelOSError):
    """Raised when a requested entity does not exist."""


def safe_handler(func):
    """Wrap ``func`` so internal errors are logged but never leak outward.

    Returns a result envelope:

    * success            -> ``{"ok": True, "data": <return value>}``
    * known HotelOSError -> ``{"ok": False, "error": <safe message>}``
    * any other error    -> ``{"ok": False, "error": SAFE_GENERIC_MESSAGE}``

    The full exception (including traceback) is written to the internal log; the
    caller only ever sees a short, safe string.
    """

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return {"ok": True, "data": func(*args, **kwargs)}
        except HotelOSError as error:
            LOGGER.warning("Handled %s in %s: %s", type(error).__name__, func.__name__, error)
            return {"ok": False, "error": str(error)}
        except Exception:
            LOGGER.exception("Unexpected error in %s", func.__name__)
            return {"ok": False, "error": SAFE_GENERIC_MESSAGE}

    return wrapper
