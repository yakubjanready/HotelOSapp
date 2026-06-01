"""Custom TCP publish/subscribe message broker for HotelOS.

Pure standard library only (socket, threading, json). The wire protocol is
"JSON-line": every message is a single JSON object terminated by a newline.

Clients send one of two message types:

    {"action": "subscribe", "topic": "<topic>"}
    {"action": "publish",   "topic": "<topic>", "payload": {...}}

When a ``publish`` arrives, its payload is forwarded to every client currently
subscribed to that topic, wrapped as ``{"topic": ..., "payload": ...}``.

Run the broker directly from the project root:

    python -m broker.broker
"""

import json
import logging
import socket
import threading

from common.constants import (
    ACTION_PUBLISH,
    ACTION_SUBSCRIBE,
    BROKER_HOST,
    BROKER_PORT,
    ENCODING,
    LOG_FORMAT,
    MESSAGE_KEY_ACTION,
    MESSAGE_KEY_PAYLOAD,
    MESSAGE_KEY_TOPIC,
    SOCKET_BACKLOG,
)

LOGGER = logging.getLogger("hotelos.broker")


class _ClientConnection:
    """A single connected client: its socket, address, and a write lock.

    The write lock guarantees that concurrent broadcasts to the same client
    never interleave their bytes on the wire.
    """

    def __init__(self, sock, address):
        self.sock = sock
        self.address = address
        self.reader = sock.makefile("r", encoding=ENCODING)
        self._write_lock = threading.Lock()

    def send(self, message):
        """Serialize ``message`` and send it as one JSON line to the client."""
        data = (json.dumps(message) + "\n").encode(ENCODING)
        with self._write_lock:
            self.sock.sendall(data)

    def close(self):
        """Close the reader and socket, ignoring already-closed errors."""
        for resource in (self.reader, self.sock):
            try:
                resource.close()
            except OSError:
                pass


class Broker:
    """In-memory pub/sub broker that fans messages out to topic subscribers."""

    def __init__(self, host=BROKER_HOST, port=BROKER_PORT):
        self._host = host
        self._port = port
        self._server_sock = None
        self._subscribers = {}  # topic -> set[_ClientConnection]
        self._lock = threading.Lock()
        self._running = False

    def start(self):
        """Bind, listen, and accept clients until :meth:`stop` is called."""
        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_sock.bind((self._host, self._port))
        self._server_sock.listen(SOCKET_BACKLOG)
        self._running = True
        LOGGER.info("Broker started on %s:%d", self._host, self._port)
        try:
            self._accept_loop()
        finally:
            self.stop()

    def stop(self):
        """Stop accepting connections and close the server socket."""
        if not self._running:
            return
        self._running = False
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
        LOGGER.info("Broker stopped")

    def _accept_loop(self):
        """Accept incoming connections and hand each off to its own thread."""
        while self._running:
            try:
                sock, address = self._server_sock.accept()
            except OSError:
                break  # server socket was closed during shutdown
            conn = _ClientConnection(sock, address)
            thread = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            thread.start()
            LOGGER.info("Client connected: %s", address)

    def _handle_client(self, conn):
        """Read JSON-line messages from one client until it disconnects."""
        try:
            for line in conn.reader:
                stripped = line.strip()
                if stripped:
                    self._dispatch(conn, stripped)
        except OSError as error:
            LOGGER.warning("Connection error from %s: %s", conn.address, error)
        finally:
            self._cleanup(conn)
            conn.close()
            LOGGER.info("Client disconnected: %s", conn.address)

    def _dispatch(self, conn, line):
        """Parse one raw line and route it; never raises to the caller."""
        try:
            message = json.loads(line)
        except json.JSONDecodeError as error:
            LOGGER.warning("Invalid JSON from %s: %s", conn.address, error)
            return
        if not isinstance(message, dict):
            LOGGER.warning("Non-object message from %s: %r", conn.address, message)
            return
        action = message.get(MESSAGE_KEY_ACTION)
        if action == ACTION_SUBSCRIBE:
            self._subscribe(conn, message.get(MESSAGE_KEY_TOPIC))
        elif action == ACTION_PUBLISH:
            self._publish(message.get(MESSAGE_KEY_TOPIC), message.get(MESSAGE_KEY_PAYLOAD))
        else:
            LOGGER.warning("Unknown action from %s: %r", conn.address, action)

    def _subscribe(self, conn, topic):
        """Register ``conn`` as a subscriber of ``topic``."""
        if not topic:
            LOGGER.warning("Subscribe without topic from %s", conn.address)
            return
        with self._lock:
            self._subscribers.setdefault(topic, set()).add(conn)
        LOGGER.info("%s subscribed to '%s'", conn.address, topic)

    def _publish(self, topic, payload):
        """Forward ``payload`` to every current subscriber of ``topic``."""
        if not topic:
            LOGGER.warning("Publish without topic")
            return
        with self._lock:
            targets = list(self._subscribers.get(topic, ()))
        message = {MESSAGE_KEY_TOPIC: topic, MESSAGE_KEY_PAYLOAD: payload}
        for conn in targets:
            try:
                conn.send(message)
            except OSError as error:
                LOGGER.warning("Failed to deliver to %s: %s", conn.address, error)
        LOGGER.info("Published to '%s' -> %d subscriber(s)", topic, len(targets))

    def _cleanup(self, conn):
        """Remove a disconnected client from every topic it subscribed to."""
        with self._lock:
            for subscribers in self._subscribers.values():
                subscribers.discard(conn)


def main():
    """Configure logging and run the broker until interrupted."""
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    broker = Broker()
    try:
        broker.start()
    except KeyboardInterrupt:
        LOGGER.info("Shutdown requested")
        broker.stop()


if __name__ == "__main__":
    main()
