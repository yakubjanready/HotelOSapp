"""Email (SendGrid) and SMS (Twilio) adapters with mock fallbacks.

If the relevant key is absent the mock implementation is used (it logs and
reports success), so notifications work with zero real credentials.
"""

from dataclasses import dataclass

import httpx

from common.config import get_settings
from common.logging_config import get_logger

LOGGER = get_logger(__name__)
_SENDGRID_URL = "https://api.sendgrid.com/v3/mail/send"


@dataclass
class SendResult:
    """Outcome of a send attempt."""

    status: str  # sent / failed
    provider: str


class MockEmailProvider:
    name = "mock"

    def send(self, to, subject, body):
        LOGGER.info("MOCK email -> %s | %s", to, subject)
        return SendResult(status="sent", provider=self.name)


class SendGridEmailProvider:
    name = "sendgrid"

    def __init__(self, api_key, sender):
        self._key = api_key
        self._sender = sender

    def send(self, to, subject, body):
        response = httpx.post(
            _SENDGRID_URL,
            headers={"Authorization": f"Bearer {self._key}"},
            json={
                "personalizations": [{"to": [{"email": to}]}],
                "from": {"email": self._sender},
                "subject": subject,
                "content": [{"type": "text/plain", "value": body}],
            },
            timeout=15.0,
        )
        ok = response.status_code < 300
        return SendResult(status="sent" if ok else "failed", provider=self.name)


class MockSmsProvider:
    name = "mock"

    def send(self, to, body):
        LOGGER.info("MOCK sms -> %s | %s", to, body[:60])
        return SendResult(status="sent", provider=self.name)


class TwilioSmsProvider:
    name = "twilio"

    def __init__(self, sid, token, sender):
        self._sid = sid
        self._token = token
        self._sender = sender

    def send(self, to, body):
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{self._sid}/Messages.json",
            auth=(self._sid, self._token),
            data={"To": to, "From": self._sender, "Body": body},
            timeout=15.0,
        )
        ok = response.status_code < 300
        return SendResult(status="sent" if ok else "failed", provider=self.name)


def get_email_provider():
    """Return the SendGrid provider if configured, else the mock."""
    settings = get_settings()
    if settings.sendgrid_api_key:
        LOGGER.info("Email: SendGrid")
        return SendGridEmailProvider(settings.sendgrid_api_key, settings.sendgrid_from_email)
    LOGGER.info("Email: MOCK mode (no SendGrid key)")
    return MockEmailProvider()


def get_sms_provider():
    """Return the Twilio provider if configured, else the mock."""
    settings = get_settings()
    if settings.twilio_account_sid and settings.twilio_auth_token:
        LOGGER.info("SMS: Twilio")
        return TwilioSmsProvider(
            settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from_number
        )
    LOGGER.info("SMS: MOCK mode (no Twilio credentials)")
    return MockSmsProvider()
