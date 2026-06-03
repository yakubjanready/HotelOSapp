"""Project-wide named constants for HotelOS.

This module is the single source of truth for every magic value used across the
broker, services, and dashboard. No other module should hard-code these values;
import them from here instead so the whole system stays consistent.
"""

import os

# ---------------------------------------------------------------------------
# Room states (housekeeping lifecycle)
# ---------------------------------------------------------------------------
ROOM_CLEAN = "clean"
ROOM_DIRTY = "dirty"
ROOM_CLEANING = "cleaning"
ROOM_MAINTENANCE = "maintenance"
ROOM_OCCUPIED = "occupied"

ROOM_STATES = (
    ROOM_CLEAN,
    ROOM_DIRTY,
    ROOM_CLEANING,
    ROOM_MAINTENANCE,
    ROOM_OCCUPIED,
)

# ---------------------------------------------------------------------------
# Room types
# ---------------------------------------------------------------------------
ROOM_TYPE_SINGLE = "single"
ROOM_TYPE_DOUBLE = "double"
ROOM_TYPE_SUITE = "suite"
ROOM_TYPE_ACCESSIBLE = "accessible"

ROOM_TYPES = (
    ROOM_TYPE_SINGLE,
    ROOM_TYPE_DOUBLE,
    ROOM_TYPE_SUITE,
    ROOM_TYPE_ACCESSIBLE,
)

# ---------------------------------------------------------------------------
# Urgency levels mapped to a numeric priority (lower number = higher priority)
# ---------------------------------------------------------------------------
URGENCY_CRITICAL = "critical"
URGENCY_HIGH = "high"
URGENCY_NORMAL = "normal"
URGENCY_LOW = "low"

URGENCY_PRIORITY = {
    URGENCY_CRITICAL: 1,
    URGENCY_HIGH: 2,
    URGENCY_NORMAL: 3,
    URGENCY_LOW: 4,
}

# ---------------------------------------------------------------------------
# Order states (room-service / kitchen lifecycle)
# ---------------------------------------------------------------------------
ORDER_RECEIVED = "received"
ORDER_PREPARING = "preparing"
ORDER_DELIVERING = "delivering"
ORDER_DELIVERED = "delivered"

ORDER_STATES = (
    ORDER_RECEIVED,
    ORDER_PREPARING,
    ORDER_DELIVERING,
    ORDER_DELIVERED,
)

# Room-service ordering rules (validated on every order).
# Kitchen working hours, as UTC hours [open, close): 06:00–23:59.
ROOMSERVICE_OPEN_HOUR = 6
ROOMSERVICE_CLOSE_HOUR = 24
# Maximum total quantity of items in a single order.
MAX_ORDER_ITEMS = 20
MENU_CATEGORIES = ("breakfast", "starter", "main", "drink", "dessert")

# ---------------------------------------------------------------------------
# Prices (currency: USD). Room prices are per night.
# ---------------------------------------------------------------------------
ROOM_PRICES = {
    ROOM_TYPE_SINGLE: 80.0,
    ROOM_TYPE_DOUBLE: 120.0,
    ROOM_TYPE_SUITE: 250.0,
    ROOM_TYPE_ACCESSIBLE: 110.0,
}

# Menu item -> price. Keys double as the canonical menu item identifiers.
MENU_PRICES = {
    "breakfast": 15.0,
    "lunch": 22.0,
    "dinner": 30.0,
    "coffee": 4.0,
    "sandwich": 9.0,
    "salad": 11.0,
    "dessert": 8.0,
}

# ---------------------------------------------------------------------------
# Service charges (extra fees added to the guest bill)
# ---------------------------------------------------------------------------
MINIBAR_CHARGE = 12.0
LATE_CHECKOUT_CHARGE = 25.0
LAUNDRY_CHARGE = 18.0
SPA_CHARGE = 60.0

SERVICE_CHARGES = {
    "minibar": MINIBAR_CHARGE,
    "late_checkout": LATE_CHECKOUT_CHARGE,
    "laundry": LAUNDRY_CHARGE,
    "spa": SPA_CHARGE,
}

# ---------------------------------------------------------------------------
# Network ports: the custom broker and each of the five services
# ---------------------------------------------------------------------------
BROKER_PORT = 9000

RESERVATION_SERVICE_PORT = 9001
HOUSEKEEPING_SERVICE_PORT = 9002
ROOMSERVICE_SERVICE_PORT = 9003
BILLING_SERVICE_PORT = 9004
DASHBOARD_SERVICE_PORT = 8000  # the operator-facing web panel lives on 8000
MAINTENANCE_SERVICE_PORT = 9006
AUTH_SERVICE_PORT = 8001
API_GATEWAY_PORT = 8080
ADMIN_SERVICE_PORT = 9300
VIDEO_SERVICE_PORT = 9100
MEDIA_SERVICE_PORT = 9400

SERVICE_PORTS = {
    "reservation": RESERVATION_SERVICE_PORT,
    "housekeeping": HOUSEKEEPING_SERVICE_PORT,
    "roomservice": ROOMSERVICE_SERVICE_PORT,
    "billing": BILLING_SERVICE_PORT,
    "dashboard": DASHBOARD_SERVICE_PORT,
    "maintenance": MAINTENANCE_SERVICE_PORT,
}

# ---------------------------------------------------------------------------
# Networking defaults
# ---------------------------------------------------------------------------
# Where broker CLIENTS connect. Locally this is the loopback address; under
# docker-compose each service sets HOTELOS_BROKER_HOST to the broker's service
# name (e.g. "broker") so containers can reach it across the compose network.
BROKER_HOST = os.environ.get("HOTELOS_BROKER_HOST", "127.0.0.1")

# Where SERVERS bind (the broker and every uvicorn service). 0.0.0.0 makes them
# reachable from other containers / the host; override with HOTELOS_BIND_HOST.
BIND_HOST = os.environ.get("HOTELOS_BIND_HOST", "0.0.0.0")

# ---------------------------------------------------------------------------
# Broker protocol and networking internals (JSON-line protocol)
# ---------------------------------------------------------------------------
ENCODING = "utf-8"
SOCKET_BACKLOG = 50
RECONNECT_DELAY_SECONDS = 2.0
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

# Client -> broker action verbs
ACTION_SUBSCRIBE = "subscribe"
ACTION_PUBLISH = "publish"

# Message envelope keys (used both on the wire and when delivering messages)
MESSAGE_KEY_ACTION = "action"
MESSAGE_KEY_TOPIC = "topic"
MESSAGE_KEY_PAYLOAD = "payload"

# ---------------------------------------------------------------------------
# Maintenance request lifecycle states
# ---------------------------------------------------------------------------
REQUEST_OPEN = "open"
REQUEST_IN_PROGRESS = "in_progress"
REQUEST_RESOLVED = "resolved"

REQUEST_STATES = (
    REQUEST_OPEN,
    REQUEST_IN_PROGRESS,
    REQUEST_RESOLVED,
)

# ---------------------------------------------------------------------------
# Staff roles
# ---------------------------------------------------------------------------
ROLE_RECEPTIONIST = "receptionist"
ROLE_CLEANER = "cleaner"
ROLE_TECHNICIAN = "technician"

# ---------------------------------------------------------------------------
# Billing defaults
# ---------------------------------------------------------------------------
DEFAULT_DISCOUNT_RATE = 0.0  # fraction in [0.0, 1.0]; 0.0 means no discount

# ---------------------------------------------------------------------------
# Validation rules
# ---------------------------------------------------------------------------
ROOM_NO_MIN = 100
ROOM_NO_MAX = 9999
GUEST_NAME_MAX_LENGTH = 100
# Allowed guest-name characters: a leading letter, then letters, spaces, dots,
# apostrophes, and hyphens (covers names like "O'Neil" or "Anne-Marie").
GUEST_NAME_PATTERN = r"^[A-Za-z][A-Za-z .'\-]*$"

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
# NOTE: this is a development default. In production the token must come from a
# secret store / environment variable, never be committed in source control.
API_TOKEN = "hotelos-dev-secret-token"

# ---------------------------------------------------------------------------
# Event topics (published/consumed through the broker)
# ---------------------------------------------------------------------------
TOPIC_GUEST_CHECKED_IN = "guest.checked_in"
TOPIC_ROOM_VACATED = "room.vacated"
TOPIC_ORDER_CREATED = "order.created"
TOPIC_ORDER_STATUS_CHANGED = "order.status_changed"
TOPIC_ORDER_CHARGED = "order.charged"
TOPIC_ROOM_STATUS_CHANGED = "room.status_changed"
TOPIC_MAINTENANCE_REPORTED = "maintenance.reported"
TOPIC_MAINTENANCE_ASSIGNED = "maintenance.assigned"
TOPIC_MAINTENANCE_RESOLVED = "maintenance.resolved"
TOPIC_PAYMENT_RECORDED = "payment.recorded"
TOPIC_CONCIERGE_REQUESTED = "concierge.requested"
TOPIC_CONCIERGE_UPDATED = "concierge.updated"
TOPIC_VIDEO_CALL_REQUESTED = "video.call_requested"
TOPIC_VIDEO_CALL_ENDED = "video.call_ended"

# ---------------------------------------------------------------------------
# Billing
# ---------------------------------------------------------------------------
TAX_RATE = 0.10  # 10% tax applied to the (discounted) folio subtotal
CURRENCY = "usd"

# ---------------------------------------------------------------------------
# Concierge
# ---------------------------------------------------------------------------
CONCIERGE_SERVICE_PORT = 9200
# Guests can request services directly from their portal; "housekeeping" and
# "maintenance" route a cleaning/repair ask through the concierge desk, and
# "message" is a free-text note to the desk (lightweight chat).
CONCIERGE_KINDS = (
    "spa",
    "restaurant",
    "transport",
    "wakeup",
    "housekeeping",
    "maintenance",
    "message",
    "other",
)
CONCIERGE_STATES = ("requested", "in_progress", "done")

# ---------------------------------------------------------------------------
# Room-assignment preferences
# ---------------------------------------------------------------------------
PROXIMITY_ELEVATOR = "elevator"
PROXIMITY_STAIRS = "stairs"

# ---------------------------------------------------------------------------
# Billing / identifiers
# ---------------------------------------------------------------------------
MIN_NIGHTS = 1  # an early checkout is still billed as at least one night
GUEST_ID_PREFIX = "G"
ORDER_ID_PREFIX = "O"
ISSUE_ID_PREFIX = "M"

# ---------------------------------------------------------------------------
# Housekeeping
# ---------------------------------------------------------------------------
# Simulated time a cleaning takes between the CLEANING and CLEAN status events.
CLEAN_DURATION_SECONDS = 1.0

# Cleaning-task lifecycle (auto-assigned to a cleaner on room.vacated).
TASK_ASSIGNED = "assigned"   # created + assigned, waiting for the cleaner to start
TASK_CLEANING = "cleaning"   # cleaner started; room locked to them, timer running
TASK_DONE = "done"           # completed with a mandatory photo
TASK_ACTIVE_STATES = (TASK_ASSIGNED, TASK_CLEANING)

# A cleaner has this long to finish once started; beyond it the task is overdue.
HOUSEKEEPING_DEADLINE_MINUTES = 60
# How often the service scans for overdue cleaning tasks to auto-warn.
HOUSEKEEPING_OVERDUE_CHECK_SECONDS = 60
HOUSEKEEPER_ROLE_NAME = "housekeeper"

# Broker topic carrying cleaning-task changes (dashboard + notifications).
TOPIC_HOUSEKEEPING_TASK = "housekeeping.task"

# ---------------------------------------------------------------------------
# Staff presence + live activity board (Redis-backed; admin/manager only)
# ---------------------------------------------------------------------------
PRESENCE_PREFIX = "presence:"
# A presence record expires this many seconds after the last heartbeat, so a
# crashed/closed client drops offline automatically.
PRESENCE_TTL_SECONDS = 45
# How often the activity board is recomputed and pushed to admins.
ACTIVITY_TICK_SECONDS = 5
# Only holders of this permission receive the staff activity board
# (general_manager has it; super_admin via the wildcard). No one else.
STAFF_MONITOR_PERMISSION = "reports:view"

# ---------------------------------------------------------------------------
# Guest temporary accounts (issued at check-in, deactivated at check-out)
# ---------------------------------------------------------------------------
# A guest logs in with a short login (e.g. "room204"); internally that maps to
# an email under this domain so the existing email+password login still works.
GUEST_EMAIL_DOMAIN = "guest.hotelos.local"
GUEST_ROLE_NAME = "guest"
GUEST_LOGIN_PREFIX = "room"
GUEST_PASSWORD_LENGTH = 10  # one-time random password shown only on the receipt

# Hotel identity + guest Wi-Fi printed on the check-in receipt.
HOTEL_NAME = "HotelOS Grand"
HOTEL_WIFI_SSID = "HotelOS-Guest"
HOTEL_WIFI_PASSWORD = "welcome-guest"

# ---------------------------------------------------------------------------
# Media / photo evidence (immutable, append-only)
# ---------------------------------------------------------------------------
# Uploaded task-evidence photos are validated by content type, extension, and
# magic bytes, and capped in size. They are write-once: no delete endpoint
# exists and photos:delete is hard-denied for every role (see common.rbac).
MEDIA_MAX_BYTES = 10 * 1024 * 1024  # 10 MiB per photo
MEDIA_DEFAULT_KIND = "task_evidence"

# Accepted image content types -> canonical file extension.
MEDIA_ALLOWED_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}

# Leading magic bytes that must match the declared content type (anti-spoofing).
# Each entry is a list of acceptable prefixes; WEBP is checked separately
# because its signature is "RIFF....WEBP" (bytes 0-3 and 8-11).
MEDIA_MAGIC = {
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "image/gif": [b"GIF87a", b"GIF89a"],
    "image/webp": [],  # validated via _is_webp in the media service
}
