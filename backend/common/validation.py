"""Input validation helpers for HotelOS.

Each validator returns a *cleaned* value on success or raises
:class:`common.errors.ValidationError` on failure. Centralizing validation here
keeps untrusted input from reaching the domain models and services.

Example::

    from common.validation import validate_guest_name, validate_urgency

    name = validate_guest_name("  John Doe  ")   # -> "John Doe"
    level = validate_urgency("high")             # -> "high"
    validate_guest_name("Robert'); DROP TABLE--")  # raises ValidationError
"""

import re

from common.constants import (
    GUEST_NAME_MAX_LENGTH,
    GUEST_NAME_PATTERN,
    MENU_PRICES,
    ROOM_NO_MAX,
    ROOM_NO_MIN,
    ROOM_TYPES,
    URGENCY_PRIORITY,
)
from common.errors import ValidationError

_GUEST_NAME_RE = re.compile(GUEST_NAME_PATTERN)


def validate_room_no(value, inventory):
    """Return ``value`` as an int if it is a real, in-range room in ``inventory``."""
    try:
        room_no = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"Room number must be an integer: {value!r}")
    if not ROOM_NO_MIN <= room_no <= ROOM_NO_MAX:
        raise ValidationError(f"Room number out of range: {room_no}")
    if room_no not in inventory:
        raise ValidationError(f"Unknown room number: {room_no}")
    return room_no


def validate_guest_name(value):
    """Return a trimmed guest name, or raise if empty/too long/illegal chars."""
    if not isinstance(value, str):
        raise ValidationError("Guest name must be text.")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError("Guest name must not be empty.")
    if len(cleaned) > GUEST_NAME_MAX_LENGTH:
        raise ValidationError("Guest name is too long.")
    if not _GUEST_NAME_RE.match(cleaned):
        raise ValidationError("Guest name contains invalid characters.")
    return cleaned


def validate_room_type(value):
    """Return ``value`` if it is a known room type, else raise."""
    if value not in ROOM_TYPES:
        raise ValidationError(f"Unknown room type: {value!r}")
    return value


def validate_order_items(items):
    """Return the list of items if every one exists on the menu, else raise."""
    if not items:
        raise ValidationError("Order must contain at least one item.")
    cleaned = []
    for item in items:
        if item not in MENU_PRICES:
            raise ValidationError(f"Unknown menu item: {item!r}")
        cleaned.append(item)
    return cleaned


def validate_urgency(value):
    """Return ``value`` if it is a known urgency level, else raise."""
    if value not in URGENCY_PRIORITY:
        raise ValidationError(f"Unknown urgency level: {value!r}")
    return value
