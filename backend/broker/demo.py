"""Manual smoke test for the HotelOS broker.

Open two terminals from the project root:

    1) Start the broker:
           python -m broker.broker

    2) Run this demo:
           python -m broker.demo

The demo subscribes to a topic, publishes one message to it, and prints the
payload it receives back through the broker.
"""

import logging
import time

from common.broker_client import BrokerClient
from common.constants import LOG_FORMAT

DEMO_TOPIC = "demo.greeting"
DELIVERY_WAIT_SECONDS = 0.5


def _on_message(topic, payload):
    """Print any message delivered on the subscribed topic."""
    print(f"Received on '{topic}': {payload}")


def main():
    """Subscribe, publish a test message, and wait for delivery."""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    client = BrokerClient()
    client.connect()
    client.subscribe(DEMO_TOPIC, _on_message)
    time.sleep(DELIVERY_WAIT_SECONDS)  # let the subscription register
    client.publish(DEMO_TOPIC, {"message": "Hello, HotelOS!"})
    time.sleep(DELIVERY_WAIT_SECONDS)  # let the message be delivered
    client.close()


if __name__ == "__main__":
    main()
