"""Payment provider adapter (Stripe with a mock fallback).

``get_payment_provider`` returns the real Stripe provider when a secret key is
configured, otherwise a mock provider that auto-succeeds. So billing works out
of the box without any Stripe account.
"""

import uuid
from dataclasses import dataclass

import httpx

from common.config import get_settings
from common.logging_config import get_logger

LOGGER = get_logger(__name__)
_STRIPE_PAYMENT_INTENTS = "https://api.stripe.com/v1/payment_intents"


@dataclass
class PaymentResult:
    """Outcome of a payment attempt."""

    status: str  # succeeded / pending / failed
    provider: str  # stripe / mock
    provider_ref: str


class MockPaymentProvider:
    """Dev/test provider: records a successful payment without any network call."""

    name = "mock"

    def create_payment(self, amount, currency, description):
        ref = "mock_" + uuid.uuid4().hex[:18]
        LOGGER.info("MOCK payment %.2f %s (%s) -> %s", amount, currency, description, ref)
        return PaymentResult(status="succeeded", provider=self.name, provider_ref=ref)


class StripePaymentProvider:
    """Real provider: creates and confirms a Stripe PaymentIntent (test mode).

    Exercised only when ``STRIPE_SECRET_KEY`` is set; in dev the mock is used.
    """

    name = "stripe"

    def __init__(self, secret_key):
        self._key = secret_key

    def create_payment(self, amount, currency, description):
        response = httpx.post(
            _STRIPE_PAYMENT_INTENTS,
            auth=(self._key, ""),
            data={
                "amount": int(round(amount * 100)),  # smallest currency unit
                "currency": currency,
                "description": description,
                "confirm": "true",
                "payment_method": "pm_card_visa",  # Stripe test token
                "automatic_payment_methods[enabled]": "true",
                "automatic_payment_methods[allow_redirects]": "never",
            },
            timeout=20.0,
        )
        response.raise_for_status()
        intent = response.json()
        return PaymentResult(
            status=intent.get("status", "pending"),
            provider=self.name,
            provider_ref=intent["id"],
        )


def get_payment_provider():
    """Return the Stripe provider if a key is configured, else the mock."""
    settings = get_settings()
    if settings.stripe_secret_key:
        LOGGER.info("Payments: Stripe (live key configured)")
        return StripePaymentProvider(settings.stripe_secret_key)
    LOGGER.info("Payments: MOCK mode (no Stripe key)")
    return MockPaymentProvider()
