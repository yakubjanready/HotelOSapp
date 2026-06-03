"""Idempotent domain seed: room types, rooms, menu, technicians, guests, stays.

Run after migrations:  ``python -m domain.seed``
Each table is seeded only when empty, so re-running is safe.
"""

import asyncio
import datetime as dt

from sqlalchemy import func, select

from common.db import SessionFactory
from common.logging_config import get_logger
from domain.models import (
    Charge,
    Guest,
    MenuItem,
    Reservation,
    Room,
    RoomType,
    Setting,
    Technician,
)

LOGGER = get_logger(__name__)

_REF = dt.datetime(2026, 6, 1, 12, 0, 0, tzinfo=dt.timezone.utc)

# (code, name, base_price, capacity)
ROOM_TYPES = [
    ("single", "Standard", 80, 2),
    ("double", "Deluxe", 120, 2),
    ("suite", "Suite", 250, 4),
    ("accessible", "Accessible", 110, 2),
    ("presidential", "Presidential", 600, 6),
]

# Per-floor room-type pattern (10 rooms per floor, 3 floors => 30 rooms).
_TYPE_PATTERN = [
    "single",
    "double",
    "single",
    "suite",
    "double",
    "accessible",
    "single",
    "double",
    "suite",
    "presidential",
]
_INHOUSE_ROOMS = [103, 107, 202, 205, 301, 308]
# Corridor indices that sit away from the elevator (1, 2, 6) and the end
# stairwell / emergency exit, so they form the quiet zone.
_QUIET_INDICES = (4, 5, 8, 9)

# (code, name, category, price)
MENU_ITEMS = [
    ("continental_breakfast", "Continental Breakfast", "breakfast", 18),
    ("american_breakfast", "American Breakfast", "breakfast", 22),
    ("fresh_fruit_plate", "Fresh Fruit Plate", "breakfast", 12),
    ("club_sandwich", "Club Sandwich", "main", 16),
    ("caesar_salad", "Caesar Salad", "main", 14),
    ("margherita_pizza", "Margherita Pizza", "main", 19),
    ("grilled_salmon", "Grilled Salmon", "main", 28),
    ("beef_burger", "Wagyu Beef Burger", "main", 24),
    ("pasta_carbonara", "Pasta Carbonara", "main", 21),
    ("vegetable_curry", "Vegetable Curry", "main", 18),
    ("tomato_soup", "Tomato Soup", "starter", 9),
    ("cheese_platter", "Artisan Cheese Platter", "starter", 17),
    ("espresso", "Espresso", "drink", 4),
    ("cappuccino", "Cappuccino", "drink", 5),
    ("fresh_orange_juice", "Fresh Orange Juice", "drink", 7),
    ("sparkling_water", "Sparkling Water", "drink", 4),
    ("house_red_wine", "House Red Wine", "drink", 12),
    ("chocolate_lava_cake", "Chocolate Lava Cake", "dessert", 11),
    ("cheesecake", "New York Cheesecake", "dessert", 10),
    ("ice_cream_trio", "Ice Cream Trio", "dessert", 9),
    ("tiramisu", "Tiramisu", "dessert", 11),
]

# (code, name, is_available)
TECHNICIANS = [
    ("T1", "Carol Mendez", True),
    ("T2", "Dave Park", True),
    ("T3", "Erin Walsh", False),
]

# (key, value) application settings
SETTINGS = [
    ("hotel_name", "HotelOS Grand"),
    ("currency", "usd"),
    ("tax_rate", "0.10"),
    ("languages", "en,uz,ru"),
    ("timezone", "UTC"),
]

# (full_name, email, phone, document_id)
GUESTS = [
    ("John Carter", "john.carter@example.com", "+1-202-555-0101", "P1234567"),
    ("Maria Lopez", "maria.lopez@example.com", "+1-202-555-0102", "P2345678"),
    ("Liam O'Brien", "liam.obrien@example.com", "+1-202-555-0103", "P3456789"),
    ("Yuki Tanaka", "yuki.tanaka@example.com", "+81-3-5555-0104", "P4567890"),
    ("Sofia Rossi", "sofia.rossi@example.com", "+39-06-5555-0105", "P5678901"),
    ("Ahmed Hassan", "ahmed.hassan@example.com", "+20-2-5555-0106", "P6789012"),
    ("Emma Wilson", "emma.wilson@example.com", "+44-20-5555-0107", "P7890123"),
    ("Noah Schmidt", "noah.schmidt@example.com", "+49-30-5555-0108", "P8901234"),
    ("Olivia Brown", "olivia.brown@example.com", "+1-202-555-0109", "P9012345"),
]


async def _is_empty(session, model):
    return (await session.scalar(select(func.count()).select_from(model))) == 0


def _build_rooms():
    """Return room rows; the in-house rooms are pre-marked occupied."""
    rows = []
    for floor in (1, 2, 3):
        for index in range(1, 11):
            room_no = floor * 100 + index
            room_type = _TYPE_PATTERN[index - 1]
            near = index in (1, 2, 6)
            days = (room_no % 11) + 1
            occupied = room_no in _INHOUSE_ROOMS
            rows.append(
                Room(
                    room_no=room_no,
                    room_type_code=room_type,
                    floor=floor,
                    near_elevator=near,
                    quiet_zone=index in _QUIET_INDICES,
                    status="occupied" if occupied else "clean",
                    last_cleaned_at=_REF - dt.timedelta(days=days),
                )
            )
    return rows


async def seed():
    """Seed every domain table that is currently empty."""
    async with SessionFactory() as session:
        prices = {code: price for code, _, price, _ in ROOM_TYPES}

        if await _is_empty(session, RoomType):
            session.add_all(
                RoomType(code=c, name=n, base_price=p, capacity=cap) for c, n, p, cap in ROOM_TYPES
            )
        if await _is_empty(session, MenuItem):
            session.add_all(
                MenuItem(code=c, name=n, category=cat, price=p) for c, n, cat, p in MENU_ITEMS
            )
        if await _is_empty(session, Technician):
            session.add_all(Technician(code=c, name=n, is_available=a) for c, n, a in TECHNICIANS)
        if await _is_empty(session, Setting):
            session.add_all(Setting(key=k, value=v) for k, v in SETTINGS)
        if await _is_empty(session, Room):
            session.add_all(_build_rooms())
        await session.flush()

        if await _is_empty(session, Guest):
            guests = [
                Guest(full_name=n, email=e, phone=ph, document_id=d) for n, e, ph, d in GUESTS
            ]
            session.add_all(guests)
            await session.flush()
            await _seed_stays(session, guests, prices)

        await _link_demo_guest(session)
        await session.commit()
    LOGGER.info("Domain seed complete (rooms, menu, technicians, guests, stays)")


async def _link_demo_guest(session):
    """Attach the demo ``guest@`` account to an in-house stay so /guest shows a room.

    Idempotent: only links a reservation if the demo guest is not already tied to
    an active stay.
    """
    from auth.models import User

    user = await session.scalar(select(User).where(User.email == "guest@hotelos.dev"))
    if user is None:
        return
    uid = str(user.id)
    already = await session.scalar(
        select(Reservation.id).where(
            Reservation.guest_user_id == uid, Reservation.status == "in_house"
        )
    )
    if already is not None:
        return
    reservation = await session.scalar(
        select(Reservation)
        .where(Reservation.status == "in_house", Reservation.guest_user_id.is_(None))
        .limit(1)
    )
    if reservation is not None:
        reservation.guest_user_id = uid
        reservation.guest_login = "guest"
        LOGGER.info("Linked demo guest account to room %s", reservation.room_no)


async def _seed_stays(session, guests, prices):
    """Create in-house reservations for the occupied rooms + a few future ones."""
    rooms = {r.room_no: r for r in (await session.scalars(select(Room))).all()}
    for guest, room_no in zip(guests, _INHOUSE_ROOMS):
        room = rooms[room_no]
        reservation = Reservation(
            guest_id=guest.id,
            room_no=room_no,
            check_in=_REF - dt.timedelta(days=1),
            nightly_rate=prices[room.room_type_code],
            status="in_house",
        )
        session.add(reservation)
        await session.flush()
        session.add(Charge(reservation_id=reservation.id, amount=12, description="Minibar"))
    # A couple of future (not-yet-arrived) bookings.
    for guest in guests[len(_INHOUSE_ROOMS) :]:
        session.add(
            Reservation(
                guest_id=guest.id,
                room_no=110,
                check_in=_REF + dt.timedelta(days=7),
                nightly_rate=prices["single"],
                status="booked",
            )
        )


if __name__ == "__main__":
    asyncio.run(seed())
