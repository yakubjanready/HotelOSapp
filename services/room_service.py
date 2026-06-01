"""Room Service (in-room dining) for HotelOS.

Accepts food orders, drives them through their lifecycle
(RECEIVED -> PREPARING -> DELIVERING -> DELIVERED), and emits broker events at
each step. When an order is delivered it publishes ``order.charged`` so the
Reception service adds the cost to the guest's bill. The service communicates
**only** through :mod:`common.broker_client`.

Orders are tracked in a :class:`collections.deque`: new orders are appended and
the queue preserves arrival order for the kitchen (FIFO), while a side dict
gives O(1) lookup by order id for status advances. Run it with::

    python -m services.room_service   # the broker must already be running
"""

import threading
from collections import deque
from typing import List

import uvicorn
from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from common.broker_client import BrokerClient
from common.constants import (
    BROKER_HOST,
    ORDER_DELIVERED,
    ORDER_ID_PREFIX,
    ORDER_RECEIVED,
    ORDER_STATES,
    ROOMSERVICE_SERVICE_PORT,
    TOPIC_ORDER_CHARGED,
    TOPIC_ORDER_CREATED,
    TOPIC_ORDER_STATUS_CHANGED,
)
from common.errors import (
    HotelOSError,
    NotFoundError,
    SAFE_GENERIC_MESSAGE,
    ValidationError,
)
from common.logging_config import get_logger
from common.models import Order
from common.seed_data import build_rooms
from common.validation import validate_order_items, validate_room_no

LOGGER = get_logger(__name__)

# HotelOS error -> HTTP status mapping for safe REST responses.
_ERROR_STATUS = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    NotFoundError: status.HTTP_404_NOT_FOUND,
}


class OrderRequest(BaseModel):
    """Incoming room-service order from an external actor (guest/app)."""

    room_no: int
    items: List[str]


class RoomService:
    """Owns the order queue and drives the order lifecycle."""

    def __init__(self, broker=None):
        # FIFO queue of Order objects in arrival order (kitchen work order).
        self._queue = deque()
        self._by_id = {}  # order_id -> Order, for O(1) advance lookups
        self._order_seq = 0
        self._lock = threading.Lock()
        self._broker = broker or BrokerClient()
        # Known room numbers (the building's rooms) used to validate input.
        self._known_rooms = {room.room_no for room in build_rooms()}

    def start(self):
        """Connect to the broker (this service only publishes events)."""
        self._broker.connect()
        LOGGER.info("Room service connected to broker")

    def create_order(self, room_no, items):
        """Validate, create a RECEIVED order, queue it, and publish it."""
        room_no = validate_room_no(room_no, self._known_rooms)
        items = validate_order_items(items)  # every item must exist on the menu
        with self._lock:
            self._order_seq += 1
            order = Order(order_id=f"{ORDER_ID_PREFIX}{self._order_seq}", room_no=room_no,
                          items=items, status=ORDER_RECEIVED)
            self._queue.append(order)
            self._by_id[order.order_id] = order
        self._publish_created(order)
        LOGGER.info("Order %s received for room %s", order.order_id, room_no)
        return order

    def advance(self, order_id):
        """Advance an order to the next lifecycle state; publish the change.

        Publishes ``order.status_changed`` on every transition and, when the
        order reaches DELIVERED, also publishes ``order.charged`` to bill the
        guest. Raises a safe error if the order is unknown or already delivered.
        """
        with self._lock:
            order = self._by_id.get(order_id)
            if order is None:
                raise NotFoundError(f"No such order: {order_id}")
            next_status = self._next_status(order.status)
            if next_status is None:
                raise ValidationError(f"Order {order_id} is already '{order.status}'.")
            order.status = next_status
            room_no, amount = order.room_no, order.total_price()
        self._publish_status(order_id, next_status)  # every transition
        if next_status == ORDER_DELIVERED:
            self._publish_charged(order_id, room_no, amount)  # bill the guest
        LOGGER.info("Order %s -> %s", order_id, next_status)
        return order

    def _next_status(self, current):
        """Return the next lifecycle state, or None if already at the end."""
        if current not in ORDER_STATES:
            return None
        index = ORDER_STATES.index(current)
        return ORDER_STATES[index + 1] if index + 1 < len(ORDER_STATES) else None

    def _publish_created(self, order):
        """Announce a newly created order on the broker."""
        self._broker.publish(TOPIC_ORDER_CREATED, {
            "order_id": order.order_id, "room_no": order.room_no,
            "items": list(order.items), "status": order.status,
            "total": order.total_price()})

    def _publish_status(self, order_id, new_status):
        """Announce an order status transition on the broker."""
        self._broker.publish(TOPIC_ORDER_STATUS_CHANGED, {
            "order_id": order_id, "status": new_status})

    def _publish_charged(self, order_id, room_no, amount):
        """Announce the delivered order's charge for Reception to bill."""
        self._broker.publish(TOPIC_ORDER_CHARGED, {
            "room_no": room_no, "amount": amount,
            "description": f"Room service order {order_id}"})

    def orders_snapshot(self):
        """Return all current orders with their statuses (arrival order)."""
        with self._lock:
            return [self._order_view(order) for order in self._queue]

    def _order_view(self, order):
        """Return one order as a plain dict for REST responses."""
        return {"order_id": order.order_id, "room_no": order.room_no,
                "items": list(order.items), "status": order.status,
                "total": order.total_price()}


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Room Service")
service = RoomService()


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


def _error_response(error):
    """Map a HotelOSError to a safe JSON response (no stack trace leaks)."""
    code = _ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST)
    return JSONResponse(status_code=code, content={"ok": False, "error": str(error)})


def _run(thunk):
    """Run ``thunk``; convert known/unknown errors into safe responses."""
    try:
        return {"ok": True, **thunk()}
    except HotelOSError as error:
        return _error_response(error)
    except Exception:  # last-resort guard: never leak a traceback to the client
        LOGGER.exception("Unhandled error in room-service endpoint")
        return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            content={"ok": False, "error": SAFE_GENERIC_MESSAGE})


@app.post("/order")
def create_order(request: OrderRequest):
    """Place a new room-service order and return it."""
    return _run(lambda: {"order": _order_view(service.create_order(request.room_no,
                                                                    request.items))})


@app.post("/order/{order_id}/advance")
def advance_order(order_id: str):
    """Advance an order to its next lifecycle state."""
    return _run(lambda: {"order": _order_view(service.advance(order_id))})


@app.get("/orders")
def orders():
    """Return all current orders and their statuses."""
    return _run(lambda: {"orders": service.orders_snapshot()})


def _order_view(order):
    """Shape an Order into a REST response body."""
    return {"order_id": order.order_id, "room_no": order.room_no,
            "items": list(order.items), "status": order.status,
            "total": order.total_price()}


def main():
    """Run the room service with Uvicorn."""
    uvicorn.run(app, host=BROKER_HOST, port=ROOMSERVICE_SERVICE_PORT)


if __name__ == "__main__":
    main()
