"""Authentication and data-redaction helpers for HotelOS.

Two responsibilities:

* :func:`require_token` — a simple shared-token check for service requests.
* :func:`to_public_view` — strips sensitive fields from a record before it is
  sent to the dashboard, so secrets such as passport numbers or full billing
  details never leave the backend.

Example::

    from common.security import require_token, to_public_view

    require_token(incoming_token)            # raises AuthError if wrong
    public = to_public_view({
        "guest_id": "G1", "full_name": "John Doe",
        "passport": "AA1234567", "nightly_rate": 120.0,
    })
    # -> {"guest_id": "G1", "display_name": "John D."}
"""

from common.constants import API_TOKEN
from common.errors import AuthError

# Fields that must never appear in a public/dashboard view.
SENSITIVE_FIELDS = frozenset(
    {
        "passport",
        "payment",
        "payment_details",
        "card",
        "card_number",
        "nightly_rate",
        "service_charges",
        "discount_rate",
    }
)


def require_token(token):
    """Return True if ``token`` matches the API token, else raise ``AuthError``."""
    if token != API_TOKEN:
        raise AuthError("Invalid or missing API token.")
    return True


def to_public_view(record):
    """Return a sanitized copy of ``record`` safe to expose on the dashboard.

    Sensitive fields are dropped, and a full name is reduced to a short display
    name (first name + last initial) so guests are not fully identifiable.
    """
    public = {key: value for key, value in record.items() if key not in SENSITIVE_FIELDS}
    if "full_name" in public:
        public["display_name"] = _short_display_name(public.pop("full_name"))
    return public


def _short_display_name(full_name):
    """Reduce a full name to "First L." form; return the single part if alone."""
    parts = full_name.split()
    if len(parts) >= 2:
        return f"{parts[0]} {parts[-1][0]}."
    return parts[0] if parts else ""
