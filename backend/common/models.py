"""Domain models for HotelOS.

These classes capture the core nouns of the system — rooms, guests, orders, and
maintenance requests — and demonstrate clean **encapsulation**: internal state
is mutated only through well-named methods and validated properties, never by
writing raw fields from the outside.
"""

from datetime import datetime

from common.constants import (
    DEFAULT_DISCOUNT_RATE,
    MENU_PRICES,
    ORDER_RECEIVED,
    REQUEST_OPEN,
    ROOM_CLEAN,
    ROOM_CLEANING,
    ROOM_DIRTY,
    ROOM_OCCUPIED,
    ROOM_STATES,
)


class Room:
    """A hotel room whose cleaning/occupancy status is a guarded state machine.

    The ``status`` field is encapsulated behind a property whose setter only
    accepts the values listed in :data:`common.constants.ROOM_STATES`. Callers
    change state through the ``mark_*`` methods rather than assigning directly.
    """

    def __init__(
        self,
        room_no,
        room_type,
        floor,
        near_elevator=False,
        status=ROOM_CLEAN,
        last_cleaned_at=None,
        current_guest_id=None,
    ):
        self.room_no = room_no
        self.room_type = room_type
        self.floor = floor
        self.near_elevator = near_elevator
        self._status = None
        self.status = status  # routed through the validating setter
        self.last_cleaned_at = last_cleaned_at
        self.current_guest_id = current_guest_id

    @property
    def status(self):
        """The room's current state (one of :data:`ROOM_STATES`)."""
        return self._status

    @status.setter
    def status(self, value):
        """Validate and set the room state, rejecting unknown values."""
        if value not in ROOM_STATES:
            raise ValueError(f"Invalid room status: {value!r}")
        self._status = value

    def mark_occupied(self, guest_id):
        """Assign a guest to the room and mark it occupied."""
        self.current_guest_id = guest_id
        self.status = ROOM_OCCUPIED

    def mark_dirty(self):
        """Flag the room as needing cleaning (e.g. after checkout)."""
        self.status = ROOM_DIRTY

    def mark_cleaning(self):
        """Mark that housekeeping has started cleaning the room."""
        self.status = ROOM_CLEANING

    def mark_clean(self):
        """Mark cleaning complete and record the cleaning timestamp."""
        self.status = ROOM_CLEAN
        self.last_cleaned_at = datetime.now()

    def __repr__(self):
        return f"Room(room_no={self.room_no!r}, status={self._status!r})"


class Guest:
    """A staying guest, their room, and the charges accrued during the stay."""

    def __init__(
        self,
        guest_id,
        full_name,
        room_no,
        check_in_date,
        nightly_rate,
        discount_rate=DEFAULT_DISCOUNT_RATE,
    ):
        self.guest_id = guest_id
        self.full_name = full_name
        self.room_no = room_no
        self.check_in_date = check_in_date
        self.nightly_rate = nightly_rate
        self.discount_rate = discount_rate
        self.service_charges = []  # list of {"amount": float, "desc": str}

    def add_charge(self, amount, desc):
        """Append a service charge (amount + description) to the guest's bill."""
        self.service_charges.append({"amount": amount, "desc": desc})

    def total_charges(self):
        """Return the summed service charges after applying the discount rate."""
        subtotal = sum(charge["amount"] for charge in self.service_charges)
        return subtotal * (1.0 - self.discount_rate)

    def __repr__(self):
        return f"Guest(guest_id={self.guest_id!r}, full_name={self.full_name!r})"


class Order:
    """A room-service order: a list of menu items with a lifecycle status."""

    def __init__(self, order_id, room_no, items=None, status=ORDER_RECEIVED):
        self.order_id = order_id
        self.room_no = room_no
        self.items = list(items) if items else []
        self.status = status

    def total_price(self):
        """Return the order total by summing each item's menu price."""
        return sum(MENU_PRICES.get(item, 0.0) for item in self.items)

    def __repr__(self):
        return f"Order(order_id={self.order_id!r}, status={self.status!r})"


class MaintenanceRequest:
    """A reported maintenance issue for a room, with urgency and assignment."""

    def __init__(
        self, issue_id, room_no, urgency, reported_at=None, status=REQUEST_OPEN, technician=None
    ):
        self.issue_id = issue_id
        self.room_no = room_no
        self.urgency = urgency
        self.reported_at = reported_at if reported_at is not None else datetime.now()
        self.status = status
        self.technician = technician

    def __repr__(self):
        return (
            f"MaintenanceRequest(issue_id={self.issue_id!r}, "
            f"urgency={self.urgency!r}, status={self.status!r})"
        )
