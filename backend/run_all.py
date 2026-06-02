"""Launch the whole HotelOS stack as separate processes, in the right order.

Starts the broker first (everything else depends on it), then the four services
and the dashboard, each as its own ``python -m`` process. Each component's port
is printed as it starts. Press Ctrl+C to stop everything cleanly.

Usage (from the project root)::

    python run_all.py
"""

import signal
import subprocess
import sys
import threading
import time

from common.constants import (
    BROKER_PORT,
    DASHBOARD_SERVICE_PORT,
    HOUSEKEEPING_SERVICE_PORT,
    MAINTENANCE_SERVICE_PORT,
    RESERVATION_SERVICE_PORT,
    ROOMSERVICE_SERVICE_PORT,
)

# Give the broker a head start so services can connect on startup; stagger the
# rest just enough to keep the console output readable.
BROKER_STARTUP_DELAY = 1.5
SERVICE_STARTUP_DELAY = 0.6
SHUTDOWN_TIMEOUT = 5.0

# (label, module to run with -m, port). The broker MUST be first.
_COMPONENTS = (
    ("broker", "broker.broker", BROKER_PORT),
    ("reception", "services.reception", RESERVATION_SERVICE_PORT),
    ("housekeeping", "services.housekeeping", HOUSEKEEPING_SERVICE_PORT),
    ("room-service", "services.room_service", ROOMSERVICE_SERVICE_PORT),
    ("maintenance", "services.maintenance", MAINTENANCE_SERVICE_PORT),
    ("dashboard", "dashboard.dashboard_service", DASHBOARD_SERVICE_PORT),
)


def _start_all():
    """Start every component in order, returning the live (label, process) list."""
    processes = []
    for label, module, port in _COMPONENTS:
        process = subprocess.Popen([sys.executable, "-m", module])
        processes.append((label, process))
        print(f"  started {label:13s} -> http://127.0.0.1:{port}  (pid {process.pid})")
        time.sleep(BROKER_STARTUP_DELAY if label == "broker" else SERVICE_STARTUP_DELAY)
    return processes


def _shutdown(processes):
    """Terminate all components (dashboard first, broker last) and wait."""
    print("\nShutting down HotelOS ...")
    for label, process in reversed(processes):
        if process.poll() is None:
            process.terminate()
    for label, process in reversed(processes):
        try:
            process.wait(timeout=SHUTDOWN_TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill()
        print(f"  stopped {label}")


def main():
    """Start the stack and keep running until interrupted (Ctrl+C / SIGTERM)."""
    stop = threading.Event()
    # Explicitly handle both signals: this also overrides the SIG_IGN that a
    # shell hands to background jobs, so Ctrl+C and `kill` both shut down cleanly.
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    print("Starting HotelOS stack ...")
    processes = _start_all()
    print("\nAll components running. Press Ctrl+C to stop.\n")
    try:
        while not stop.is_set():
            stop.wait(0.5)
    finally:
        _shutdown(processes)


if __name__ == "__main__":
    main()
