"""Room Service (in-room dining) for HotelOS — PostgreSQL backed.

Owns ``menu_items``, ``orders`` and ``order_items``. Accepts food orders, drives
them through their lifecycle (RECEIVED -> PREPARING -> DELIVERING -> DELIVERED),
and emits broker events at each step. On delivery it publishes ``order.charged``
so Reception posts the cost to the guest's folio. Run it with::

    python -m services.room_service   # broker + postgres must be running
"""

import datetime as dt
import re
import uuid
from collections import Counter
from typing import List, Optional

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BIND_HOST,
    GUEST_ROLE_NAME,
    MAX_ORDER_ITEMS,
    ORDER_DELIVERED,
    ORDER_RECEIVED,
    ORDER_STATES,
    ROOMSERVICE_CLOSE_HOUR,
    ROOMSERVICE_OPEN_HOUR,
    ROOMSERVICE_SERVICE_PORT,
    TOPIC_ORDER_CHARGED,
    TOPIC_ORDER_CREATED,
    TOPIC_ORDER_STATUS_CHANGED,
)
from common.db_sync import SessionLocal
from common.errors import ForbiddenError, NotFoundError, ValidationError
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no
from domain.models import MenuItem, Order, OrderItem
from domain.reference import room_for_guest_user, room_numbers

LOGGER = get_logger(__name__)


def _slugify(name):
    """Turn a menu item name into a stable lowercase code (e.g. 'Iced Tea' -> 'iced_tea')."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return slug or "item"


def _within_working_hours(hour):
    """Return whether ``hour`` (0-23) falls within the kitchen's open window."""
    return ROOMSERVICE_OPEN_HOUR <= hour < ROOMSERVICE_CLOSE_HOUR


class OrderRequest(BaseModel):
    """Incoming room-service order from an external actor (guest/app)."""

    room_no: Optional[int] = None  # ignored for guests (forced to their own room)
    items: List[str]


class MenuItemIn(BaseModel):
    """Create payload for a menu item (Room Service supervisor)."""

    name: str
    category: str
    price: float
    available: bool = True
    image_url: Optional[str] = None


class MenuItemPatch(BaseModel):
    """Partial update payload for a menu item; every field is optional."""

    name: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = None
    available: Optional[bool] = None
    image_url: Optional[str] = None


class RoomService:
    """Owns the order lifecycle on top of PostgreSQL."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()

    def start(self):
        """Connect to the broker (this service only publishes events)."""
        self._broker.connect()
        LOGGER.info("Room service connected to broker")

    def create_order(self, room_no, items):
        """Validate, create a RECEIVED order with its items, and publish it.

        Validation rules: the kitchen must be open, the order must contain at
        least one and at most ``MAX_ORDER_ITEMS`` items, and every item must be a
        known *available* menu item.
        """
        room_no = validate_room_no(room_no, room_numbers())
        if not items:
            raise ValidationError("Order must contain at least one item.")
        if len(items) > MAX_ORDER_ITEMS:
            raise ValidationError(f"An order may contain at most {MAX_ORDER_ITEMS} items.")
        if not _within_working_hours(dt.datetime.now(dt.timezone.utc).hour):
            raise ValidationError(
                f"Room service is closed (open {ROOMSERVICE_OPEN_HOUR:02d}:00–"
                f"{ROOMSERVICE_CLOSE_HOUR % 24:02d}:00)."
            )
        with SessionLocal() as session:
            prices = self._validated_prices(session, items)  # known + available items only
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
        """Return {code: price} for every item; raise on unknown or unavailable codes."""
        codes = set(items)
        rows = session.execute(
            select(MenuItem.code, MenuItem.price, MenuItem.available).where(
                MenuItem.code.in_(codes)
            )
        ).all()
        prices = {code: float(price) for code, price, _ in rows}
        missing = codes - set(prices)
        if missing:
            raise ValidationError(f"Unknown menu item: {sorted(missing)[0]!r}")
        unavailable = sorted(code for code, _, available in rows if not available)
        if unavailable:
            raise ValidationError(f"Item is not available: {unavailable[0]!r}")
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

    # -- menu management ----------------------------------------------------

    def list_menu(self, available_only=False):
        """Return menu items (optionally only the available ones), grouped-friendly."""
        with SessionLocal() as session:
            query = select(MenuItem).order_by(MenuItem.category, MenuItem.name)
            if available_only:
                query = query.where(MenuItem.available.is_(True))
            return [self._menu_view(item) for item in session.scalars(query).all()]

    def _menu_view(self, item):
        """Return one menu item as a plain dict."""
        return {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "category": item.category,
            "price": float(item.price),
            "available": item.available,
            "image_url": item.image_url,
        }

    def _unique_code(self, session, name):
        """Generate a unique menu code derived from a name."""
        base = _slugify(name)
        code, suffix = base, 2
        existing = set(session.scalars(select(MenuItem.code)).all())
        while code in existing:
            code, suffix = f"{base}_{suffix}", suffix + 1
        return code

    def create_menu_item(self, payload):
        """Create a new menu item and return it."""
        name = payload.name.strip()
        if not name:
            raise ValidationError("Menu item name is required.")
        if payload.price < 0:
            raise ValidationError("Price cannot be negative.")
        with SessionLocal() as session:
            item = MenuItem(
                code=self._unique_code(session, name),
                name=name,
                category=payload.category.strip() or "main",
                price=payload.price,
                available=payload.available,
                image_url=(payload.image_url or None),
            )
            session.add(item)
            session.commit()
            session.refresh(item)
            view = self._menu_view(item)
        LOGGER.info("Menu item created: %s (%s)", view["code"], view["category"])
        return view

    def update_menu_item(self, item_id, patch):
        """Apply a partial update to a menu item and return it."""
        with SessionLocal() as session:
            item = session.get(MenuItem, item_id)
            if item is None:
                raise NotFoundError("Menu item not found.")
            if patch.name is not None:
                item.name = patch.name.strip()
            if patch.category is not None:
                item.category = patch.category.strip()
            if patch.price is not None:
                if patch.price < 0:
                    raise ValidationError("Price cannot be negative.")
                item.price = patch.price
            if patch.available is not None:
                item.available = patch.available
            if patch.image_url is not None:
                item.image_url = patch.image_url or None
            session.commit()
            session.refresh(item)
            view = self._menu_view(item)
        LOGGER.info("Menu item updated: %s", view["code"])
        return view

    def delete_menu_item(self, item_id):
        """Delete a menu item (existing orders keep their captured prices)."""
        with SessionLocal() as session:
            item = session.get(MenuItem, item_id)
            if item is None:
                raise NotFoundError("Menu item not found.")
            code = item.code
            session.delete(item)
            session.commit()
        LOGGER.info("Menu item deleted: %s", code)
        return {"deleted": code}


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
def create_order(request: OrderRequest, claims=Depends(require_permission("roomservice:create"))):
    """Place a room-service order — straight to the kitchen queue.

    A guest may only order for their own room: the room is resolved from their
    active stay and any client-supplied ``room_no`` is ignored (row-level scope).
    Staff may place an order for an explicit room.
    """
    if claims.get("role") == GUEST_ROLE_NAME:
        room_no = room_for_guest_user(claims.get("sub"))
        if room_no is None:
            raise ForbiddenError("No active stay for this guest account.")
    elif request.room_no is None:
        raise ValidationError("room_no is required.")
    else:
        room_no = request.room_no
    return {"ok": True, "order": service.create_order(room_no, request.items)}


@app.post("/order/{order_id}/advance")
def advance_order(order_id: str, _=Depends(require_permission("roomservice:update"))):
    """Advance an order to its next lifecycle state (kitchen panel)."""
    return {"ok": True, "order": service.advance(order_id)}


@app.get("/orders")
def orders(_=Depends(require_permission("roomservice:view"))):
    """Return all current orders and their statuses (kitchen queue)."""
    return {"ok": True, "orders": service.orders_snapshot()}


# -- menu (browse: menu:view; manage: roomservice:update) -------------------
@app.get("/menu")
def get_menu(available: bool = False, _=Depends(require_permission("menu:view"))):
    """List menu items. ``?available=true`` returns only orderable items (guests)."""
    return {"ok": True, "menu": service.list_menu(available_only=available)}


@app.post("/menu")
def create_menu_item(body: MenuItemIn, _=Depends(require_permission("roomservice:update"))):
    """Create a menu item."""
    return {"ok": True, "item": service.create_menu_item(body)}


@app.patch("/menu/{item_id}")
def patch_menu_item(
    item_id: int, body: MenuItemPatch, _=Depends(require_permission("roomservice:update"))
):
    """Update a menu item (rename, reprice, toggle availability, set image)."""
    return {"ok": True, "item": service.update_menu_item(item_id, body)}


@app.delete("/menu/{item_id}")
def delete_menu_item(item_id: int, _=Depends(require_permission("roomservice:update"))):
    """Delete a menu item."""
    return {"ok": True, **service.delete_menu_item(item_id)}


def main():
    """Run the room service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=ROOMSERVICE_SERVICE_PORT)


if __name__ == "__main__":
    main()
