"""Room Service (in-room dining) for HotelOS — PostgreSQL backed.

Owns ``menu_items``, ``orders`` and ``order_items``. Accepts food orders, drives
them through their lifecycle (RECEIVED -> PREPARING -> DELIVERING -> DELIVERED),
and emits broker events at each step. On delivery it publishes ``order.charged``
so Reception posts the cost to the guest's folio. Run it with::

    python -m services.room_service   # broker + postgres must be running
"""

import uuid
from collections import Counter
from typing import List

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    ORDER_DELIVERED,
    ORDER_RECEIVED,
    ORDER_STATES,
    ROOMSERVICE_SERVICE_PORT,
    TOPIC_ORDER_CHARGED,
    TOPIC_ORDER_CREATED,
    TOPIC_ORDER_STATUS_CHANGED,
)
from common.db_sync import SessionLocal
from common.errors import NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no
from domain.models import MenuItem, Order, OrderItem
from domain.reference import room_numbers

LOGGER = get_logger(__name__)


class OrderRequest(BaseModel):
    """Incoming room-service order from an external actor (guest/app)."""

    room_no: int
    items: List[str]


class RoomService:
    """Owns the order lifecycle on top of PostgreSQL."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker (this service only publishes events)."""
        self._broker.connect()
        LOGGER.info("Room service connected to broker")

    def create_order(self, room_no, items):
        """Validate, create a RECEIVED order with its items, and publish it."""
        room_no = validate_room_no(room_no, room_numbers())
        if not items:
            raise ValidationError("Order must contain at least one item.")
        with SessionLocal() as session:
            prices = self._validated_prices(session, items)  # menu must contain every item
            order = Order(
                room_no=room_no, status=ORDER_RECEIVED, total=sum(prices[item] for item in items)
            )
            session.add(order)
            session.flush()
            for code, qty in Counter(items).items():
                session.add(
                    OrderItem(
                        order_id=order.id, menu_code=code, quantity=qty, unit_price=prices[code]
                    )
                )
            view = self._order_view(order, items)
            session.commit()
        self._broker.publish(TOPIC_ORDER_CREATED, view)
        LOGGER.info("Order %s received for room %s", view["order_id"], room_no)
        return view

    def _validated_prices(self, session, items):
        """Return {code: price} for every item, raising on any unknown code."""
        codes = set(items)
        rows = session.execute(
            select(MenuItem.code, MenuItem.price).where(MenuItem.code.in_(codes))
        ).all()
        prices = {code: float(price) for code, price in rows}
        missing = codes - set(prices)
        if missing:
            raise ValidationError(f"Unknown menu item: {sorted(missing)[0]!r}")
        return prices

    def advance(self, order_id):
        """Advance an order to the next lifecycle state; publish the change.

        Publishes ``order.status_changed`` on every transition and, on DELIVERED,
        also ``order.charged`` to bill the guest. Raises a safe error if the order
        is unknown or already delivered.
        """
        with SessionLocal() as session:
            order = self._get_order(session, order_id)
            next_status = self._next_status(order.status)
            if next_status is None:
                raise ValidationError(f"Order {order_id} is already '{order.status}'.")
            order.status = next_status
            room_no, amount = order.room_no, float(order.total)
            view = self._order_view(order, self._item_codes(session, order.id))
            session.commit()
        self._broker.publish(
            TOPIC_ORDER_STATUS_CHANGED, {"order_id": order_id, "status": next_status}
        )
        if next_status == ORDER_DELIVERED:
            self._broker.publish(
                TOPIC_ORDER_CHARGED,
                {
                    "room_no": room_no,
                    "amount": amount,
                    "description": f"Room service order {order_id}",
                },
            )
        LOGGER.info("Order %s -> %s", order_id, next_status)
        return view

    def _get_order(self, session, order_id):
        """Load an order FOR UPDATE by its id, or raise NotFoundError."""
        try:
            order_uuid = uuid.UUID(str(order_id))
        except (ValueError, TypeError):
            raise NotFoundError(f"No such order: {order_id}")
        order = session.scalar(select(Order).where(Order.id == order_uuid).with_for_update())
        if order is None:
            raise NotFoundError(f"No such order: {order_id}")
        return order

    def _next_status(self, current):
        """Return the next lifecycle state, or None if already at the end."""
        if current not in ORDER_STATES:
            return None
        index = ORDER_STATES.index(current)
        return ORDER_STATES[index + 1] if index + 1 < len(ORDER_STATES) else None

    def _item_codes(self, session, order_id):
        """Reconstruct the flat item-code list (with repeats) for an order."""
        items = []
        for row in session.scalars(select(OrderItem).where(OrderItem.order_id == order_id)).all():
            items.extend([row.menu_code] * row.quantity)
        return items

    def _order_view(self, order, items):
        """Return one order as a plain dict for REST/event payloads."""
        return {
            "order_id": str(order.id),
            "room_no": order.room_no,
            "items": list(items),
            "status": order.status,
            "total": float(order.total),
        }

    def orders_snapshot(self):
        """Return all orders with their statuses (arrival order)."""
        with SessionLocal() as session:
            orders = session.scalars(select(Order).order_by(Order.created_at)).all()
            return [
                self._order_view(order, self._item_codes(session, order.id)) for order in orders
            ]


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Room Service")
service = RoomService()
install_exception_handlers(app)  # global safe error handling for every endpoint


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


@app.post("/order")
def create_order(request: OrderRequest, _=Depends(require_permission("roomservice:create"))):
    """Place a new room-service order and return it."""
    return {"ok": True, "order": service.create_order(request.room_no, request.items)}


@app.post("/order/{order_id}/advance")
def advance_order(order_id: str, _=Depends(require_permission("roomservice:update"))):
    """Advance an order to its next lifecycle state."""
    return {"ok": True, "order": service.advance(order_id)}


@app.get("/orders")
def orders(_=Depends(require_permission("roomservice:view"))):
    """Return all current orders and their statuses."""
    return {"ok": True, "orders": service.orders_snapshot()}


def main():
    """Run the room service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=ROOMSERVICE_SERVICE_PORT)


if __name__ == "__main__":
    main()
