"""Billing & Folio service for HotelOS — PostgreSQL backed.

Owns ``payments``. Aggregates a guest's folio (room charges so far + posted
service charges + tax, minus payments) for an in-house reservation, and takes
payments through a pluggable provider (Stripe, or a mock fallback). Run it::

    python -m services.billing   # broker + postgres must be running
"""

import datetime as dt
from typing import Optional

import uvicorn
from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    BILLING_SERVICE_PORT,
    BIND_HOST,
    CURRENCY,
    MIN_NIGHTS,
    TAX_RATE,
    TOPIC_PAYMENT_RECORDED,
)
from common.db_sync import SessionLocal
from common.errors import NotFoundError, ValidationError
from common.integrations.payments import get_payment_provider
from common.logging_config import get_logger
from common.rbac import require_permission
from common.rest import install_exception_handlers
from common.validation import validate_room_no
from domain.models import Charge, Payment, Reservation
from domain.reference import room_numbers

LOGGER = get_logger(__name__)
_IN_HOUSE = "in_house"
_SUCCEEDED = "succeeded"


def _now():
    return dt.datetime.now(dt.timezone.utc)


class PayRequest(BaseModel):
    """Optional pay body; ``amount`` defaults to the outstanding balance."""

    amount: Optional[float] = None


class BillingService:
    """Computes folios and records payments via the configured provider."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()
        self._provider = get_payment_provider()

    def start(self):
        """Connect to the broker (this service publishes payment events)."""
        self._broker.connect()
        LOGGER.info("Billing service connected to broker (payments: %s)", self._provider.name)

    def folio(self, room_no):
        """Return the itemized folio for the in-house reservation in ``room_no``."""
        with SessionLocal() as session:
            return self._build_folio(session, self._active_reservation(session, room_no))

    def pay(self, room_no, amount=None):
        """Charge the balance (or ``amount``) via the provider and record it."""
        with SessionLocal() as session:
            reservation = self._active_reservation(session, room_no)
            folio = self._build_folio(session, reservation)
            charge_amount = round(folio["balance"] if amount is None else float(amount), 2)
            if charge_amount <= 0:
                raise ValidationError("Nothing to pay.")
            result = self._provider.create_payment(charge_amount, CURRENCY, f"Folio room {room_no}")
            session.add(
                Payment(
                    reservation_id=reservation.id,
                    amount=charge_amount,
                    currency=CURRENCY,
                    status=result.status,
                    provider=result.provider,
                    provider_ref=result.provider_ref,
                )
            )
            event = {
                "reservation_id": str(reservation.id),
                "room_no": room_no,
                "amount": charge_amount,
                "status": result.status,
                "provider": result.provider,
            }
            session.commit()
        self._broker.publish(TOPIC_PAYMENT_RECORDED, event)
        LOGGER.info(
            "Payment %.2f room %s via %s -> %s",
            charge_amount,
            room_no,
            result.provider,
            result.status,
        )
        return {
            "amount": charge_amount,
            "status": result.status,
            "provider": result.provider,
            "provider_ref": result.provider_ref,
        }

    def _active_reservation(self, session, room_no):
        """Return the in-house reservation for a validated room, or raise."""
        room_no = validate_room_no(room_no, room_numbers())
        reservation = session.scalar(
            select(Reservation).where(
                Reservation.room_no == room_no, Reservation.status == _IN_HOUSE
            )
        )
        if reservation is None:
            raise NotFoundError(f"No active reservation in room {room_no}.")
        return reservation

    def _build_folio(self, session, reservation):
        """Compute the folio breakdown (room + services + tax - payments)."""
        nights = max((_now() - reservation.check_in).days, MIN_NIGHTS)
        room_charge = float(reservation.nightly_rate) * nights
        charges = session.scalars(
            select(Charge).where(Charge.reservation_id == reservation.id)
        ).all()
        service_total = sum(float(c.amount) for c in charges)
        subtotal = room_charge + service_total
        discount = subtotal * float(reservation.discount_rate)
        tax = (subtotal - discount) * TAX_RATE
        total = subtotal - discount + tax
        paid = sum(
            float(p.amount)
            for p in session.scalars(
                select(Payment).where(
                    Payment.reservation_id == reservation.id, Payment.status == _SUCCEEDED
                )
            ).all()
        )
        return {
            "reservation_id": str(reservation.id),
            "room_no": reservation.room_no,
            "nights": nights,
            "room_charge": room_charge,
            "service_total": service_total,
            "charges": [{"amount": float(c.amount), "description": c.description} for c in charges],
            "discount": discount,
            "tax": tax,
            "total": round(total, 2),
            "paid": round(paid, 2),
            "balance": round(max(total - paid, 0.0), 2),
            "currency": CURRENCY,
        }


# ---------------------------------------------------------------------------
# FastAPI layer. All input is validated; errors are returned safely.
# ---------------------------------------------------------------------------
app = FastAPI(title="HotelOS Billing Service")
service = BillingService()
install_exception_handlers(app)


@app.on_event("startup")
def _startup():
    """Connect the service to the broker when the API starts."""
    service.start()


@app.get("/folio/{room_no}")
def folio(room_no: int, _=Depends(require_permission("billing:view"))):
    """Return the itemized folio for a room's in-house guest."""
    return {"ok": True, "folio": service.folio(room_no)}


@app.post("/folio/{room_no}/pay")
def pay(
    room_no: int,
    body: Optional[PayRequest] = None,
    _=Depends(require_permission("billing:create")),
):
    """Take a payment for the room's folio balance (or a given amount)."""
    amount = body.amount if body else None
    return {"ok": True, "payment": service.pay(room_no, amount)}


def main():
    """Run the billing service with Uvicorn."""
    uvicorn.run(app, host=BIND_HOST, port=BILLING_SERVICE_PORT)


if __name__ == "__main__":
    main()
