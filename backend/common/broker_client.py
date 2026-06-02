"""Broker client library shared by every HotelOS service.

Services never call one another directly; they communicate **only** through the
broker using :class:`BrokerClient`. Standard library only (socket, threading,
json, time).

Typical use::

    client = BrokerClient()
    client.connect()
    client.subscribe("room.state", on_room_state)   # callback runs in background
    client.publish("room.state", {"room": 101, "state": "dirty"})
"""

import json
import logging
import socket
import threading
import time

from common.constants import (
    ACTION_PUBLISH,
    ACTION_SUBSCRIBE,
    BROKER_HOST,
    BROKER_PORT,
    ENCODING,
    MESSAGE_KEY_ACTION,
    MESSAGE_KEY_PAYLOAD,
    MESSAGE_KEY_TOPIC,
    RECONNECT_DELAY_SECONDS,
)

LOGGER = logging.getLogger("hotelos.client")


class BrokerClient:
    """A reconnecting pub/sub client for the HotelOS broker.

    A background listener thread reads delivered messages and invokes the
    registered topic callbacks. If the connection drops, the client keeps
    retrying until it can reconnect, then re-subscribes to its known topics.
    """

    def __init__(self, host=BROKER_HOST, port=BROKER_PORT):
        self._host = host
        self._port = port
        self._sock = None
        self._reader = None
        self._lock = threading.RLock()
        self._callbacks = {}  # topic -> callback(topic, payload)
        self._running = False
        self._listener = None

    def connect(self):
        """Open the connection and start the background listener thread."""
        with self._lock:
            self._open_socket()
        self._running = True
        self._listener = threading.Thread(target=self._listen_loop, daemon=True)
        self._listener.start()

    def publish(self, topic, payload):
        """Publish ``payload`` to ``topic`` through the broker."""
        self._send(
            {
                MESSAGE_KEY_ACTION: ACTION_PUBLISH,
                MESSAGE_KEY_TOPIC: topic,
                MESSAGE_KEY_PAYLOAD: payload,
            }
        )

    def subscribe(self, topic, callback):
        """Subscribe to ``topic``; ``callback(topic, payload)`` runs in the listener thread."""
        self._callbacks[topic] = callback
        self._send({MESSAGE_KEY_ACTION: ACTION_SUBSCRIBE, MESSAGE_KEY_TOPIC: topic})
        LOGGER.info("Subscribed to '%s'", topic)

    def close(self):
        """Stop the listener and close the connection."""
        self._running = False
        with self._lock:
            self._close_socket()
        LOGGER.info("Client closed")

    # -- internal helpers ---------------------------------------------------

    def _open_socket(self):
        """Create the TCP connection and a buffered line reader. Holds the lock."""
        self._sock = socket.create_connection((self._host, self._port))
        self._reader = self._sock.makefile("r", encoding=ENCODING)
        LOGGER.info("Connected to broker at %s:%d", self._host, self._port)

    def _close_socket(self):
        """Close the reader and socket, ignoring already-closed errors.

        The socket is shut down first so a listener thread blocked inside
        ``readline`` wakes up and releases the reader's buffer lock; otherwise
        closing the reader would deadlock against the in-progress read.
        """
        if self._sock is not None:
            try:
                self._sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        for resource in (self._reader, self._sock):
            if resource is not None:
                try:
                    resource.close()
                except OSError:
                    pass

    def _send(self, message):
        """Send a message as one JSON line, reconnecting once on failure."""
        data = (json.dumps(message) + "\n").encode(ENCODING)
        with self._lock:
            try:
                self._sock.sendall(data)
            except OSError as error:
                LOGGER.warning("Send failed: %s; reconnecting", error)
                self._reconnect()
                self._sock.sendall(data)

    def _reconnect(self):
        """Retry connecting until it succeeds, then re-subscribe. Holds the lock."""
        self._close_socket()
        while self._running:
            try:
                self._open_socket()
                self._resubscribe()
                return
            except OSError as error:
                LOGGER.warning(
                    "Reconnect failed: %s; retrying in %ss", error, RECONNECT_DELAY_SECONDS
                )
                time.sleep(RECONNECT_DELAY_SECONDS)

    def _resubscribe(self):
        """Re-send every known subscription after reconnecting. Holds the lock."""
        for topic in self._callbacks:
            data = (
                json.dumps({MESSAGE_KEY_ACTION: ACTION_SUBSCRIBE, MESSAGE_KEY_TOPIC: topic}) + "\n"
            ).encode(ENCODING)
            self._sock.sendall(data)

    def _listen_loop(self):
        """Background thread: read delivered messages and dispatch callbacks."""
        while self._running:
            try:
                line = self._reader.readline()
            except OSError as error:
                LOGGER.warning("Listener read error: %s", error)
                line = ""
            if line == "":  # EOF: the connection dropped
                if self._running:
                    self._handle_disconnect()
                continue
            self._handle_line(line.strip())

    def _handle_disconnect(self):
        """Reconnect after the connection drops, then resume listening."""
        with self._lock:
            self._reconnect()

    def _handle_line(self, line):
        """Parse a delivered message and dispatch it to the topic callback."""
        if not line:
            return
        try:
            message = json.loads(line)
        except json.JSONDecodeError as error:
            LOGGER.warning("Invalid message from broker: %s", error)
            return
        topic = message.get(MESSAGE_KEY_TOPIC)
        callback = self._callbacks.get(topic)
        if callback is not None:
            self._invoke_callback(callback, topic, message.get(MESSAGE_KEY_PAYLOAD))

    def _invoke_callback(self, callback, topic, payload):
        """Run a subscriber callback, isolating the client from its failures."""
        try:
            callback(topic, payload)
        except Exception as error:  # isolate faults in user-supplied callbacks
            LOGGER.exception("Callback for '%s' raised: %s", topic, error)
