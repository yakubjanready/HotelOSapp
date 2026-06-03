"""Notifications worker for HotelOS — PostgreSQL backed.

Owns ``notifications``. A pure broker worker (no HTTP): it subscribes to
operational events and sends an email / SMS / in-app notification via the
configured providers (SendGrid / Twilio, or mock fallbacks), recording each in
the notifications table. Run it with::

    python -m services.notifications   # broker + postgres must be running
"""

import threading

from sqlalchemy import select

from common.broker_client import BrokerClient
from common.constants import (
    TASK_ASSIGNED,
    TOPIC_CONCIERGE_REQUESTED,
    TOPIC_GUEST_CHECKED_IN,
    TOPIC_HOUSEKEEPING_TASK,
    TOPIC_MAINTENANCE_ASSIGNED,
    TOPIC_PAYMENT_RECORDED,
)
from common.db_sync import SessionLocal
from common.integrations.messaging import get_email_provider, get_sms_provider
from common.logging_config import get_logger
from domain.models import Guest, Notification, Reservation

LOGGER = get_logger(__name__)
_IN_HOUSE = "in_house"


class NotificationsWorker:
    """Turns broker events into recorded email/SMS/in-app notifications."""

    def __init__(self, broker=None):
        self._broker = broker or BrokerClient()
        self._email = get_email_provider()
        self._sms = get_sms_provider()

    def start(self):
        """Connect to the broker and subscribe to the notification triggers."""
        self._broker.connect()
        self._broker.subscribe(TOPIC_GUEST_CHECKED_IN, self._on_checked_in)
        self._broker.subscribe(TOPIC_PAYMENT_RECORDED, self._on_payment)
        self._broker.subscribe(TOPIC_MAINTENANCE_ASSIGNED, self._on_assigned)
        self._broker.subscribe(TOPIC_CONCIERGE_REQUESTED, self._on_concierge)
        self._broker.subscribe(TOPIC_HOUSEKEEPING_TASK, self._on_housekeeping)
        LOGGER.info(
            "Notifications worker connected (email=%s, sms=%s)", self._email.name, self._sms.name
        )

    def _guest_contact(self, room_no):
        """Return (full_name, email) for the in-house guest of a room, or (None, None)."""
        with SessionLocal() as session:
            row = session.execute(
                select(Guest.full_name, Guest.email)
                .join(Reservation, Reservation.guest_id == Guest.id)
                .where(Reservation.room_no == room_no, Reservation.status == _IN_HOUSE)
            ).first()
        return (row[0], row[1]) if row else (None, None)

    def _on_checked_in(self, topic, payload):
        if not isinstance(payload, dict):
            return
        name = payload.get("full_name") or "Guest"
        room = payload.get("room_no")
        email = payload.get("email") or f"room{room}@guest.hotelos.dev"
        self._email_to(
            email, "Welcome to HotelOS", f"Dear {name}, welcome! Room {room} is ready for you."
        )

    def _on_payment(self, topic, payload):
        if not isinstance(payload, dict):
            return
        room = payload.get("room_no")
        _, email = self._guest_contact(room)
        self._email_to(
            email or f"room{room}@guest.hotelos.dev",
            "Payment receipt",
            f"We received your payment of ${payload.get('amount')}. Thank you.",
        )

    def _on_assigned(self, topic, payload):
        if not isinstance(payload, dict):
            return
        self._record(
            "inapp",
            payload.get("technician_name") or "technician",
            "sent",
            "inapp",
            "New work order",
            f"Issue {payload.get('issue_id')} (room {payload.get('room_no')}) assigned to you.",
        )

    def _on_concierge(self, topic, payload):
        if not isinstance(payload, dict):
            return
        self._record(
            "inapp",
            "concierge-desk",
            "sent",
            "inapp",
            "New guest request",
            f"{payload.get('kind')} requested for room {payload.get('room_no')}.",
        )

    def _on_housekeeping(self, topic, payload):
        """Alert a cleaner when a freshly vacated room is assigned to them."""
        if not isinstance(payload, dict) or payload.get("status") != TASK_ASSIGNED:
            return
        cleaner = payload.get("assigned_to_name") or "housekeeping"
        self._record(
            "inapp",
            cleaner,
            "sent",
            "inapp",
            "New cleaning task",
            f"Please clean room {payload.get('room_no')}.",
        )

    def _email_to(self, recipient, subject, body):
        result = self._email.send(recipient, subject, body)
        self._record("email", recipient, result.status, result.provider, subject, body)

    def _record(self, channel, recipient, status, provider, subject, body):
        with SessionLocal() as session:
            session.add(
                Notification(
                    channel=channel,
                    recipient=(recipient or "unknown")[:160],
                    subject=subject[:160],
                    body=body[:500],
                    status=status,
                    provider=provider,
                )
            )
            session.commit()
        LOGGER.info("Notification [%s] -> %s (%s/%s)", channel, recipient, provider, status)


def main():
    """Run the notifications worker until interrupted."""
    NotificationsWorker().start()
    threading.Event().wait()  # block forever; broker events drive the work


if __name__ == "__main__":
    main()
