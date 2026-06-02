"""Automated TS-01 … TS-08 scenario driver for HotelOS.

Drives the running stack through the eight acceptance scenarios by calling the
services' REST endpoints (start everything first with ``python run_all.py``).
Each scenario prints a clearly labelled block and a PASS/FAIL verdict, so the
output is easy to screenshot or copy into documentation.

Usage (from the project root, with the stack running)::

    python tests/scenarios.py
"""

import json
import threading
import time
import urllib.error
import urllib.request

from common.constants import (
    AUTH_SERVICE_PORT,
    HOUSEKEEPING_SERVICE_PORT,
    MAINTENANCE_SERVICE_PORT,
    RESERVATION_SERVICE_PORT,
    ROOMSERVICE_SERVICE_PORT,
)

_HOST = "127.0.0.1"
AUTH = f"http://{_HOST}:{AUTH_SERVICE_PORT}"
RECEPTION = f"http://{_HOST}:{RESERVATION_SERVICE_PORT}"
HOUSEKEEPING = f"http://{_HOST}:{HOUSEKEEPING_SERVICE_PORT}"
ROOMSERVICE = f"http://{_HOST}:{ROOMSERVICE_SERVICE_PORT}"
MAINTENANCE = f"http://{_HOST}:{MAINTENANCE_SERVICE_PORT}"

_PASS, _FAIL = [], []
_TOKEN = None  # JWT access token attached to every request once logged in


# ---------------------------------------------------------------------------
# Tiny HTTP helper (standard library only)
# ---------------------------------------------------------------------------
def request(method, url, body=None):
    """Send an HTTP request (with the auth token if set) and return (status, json)."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if _TOKEN:
        headers["Authorization"] = f"Bearer {_TOKEN}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def login(email="superadmin@hotelos.dev", password="Admin!2026"):
    """Log in via the auth service and store the access token for later requests."""
    global _TOKEN
    _TOKEN = None  # the login endpoint itself is public
    code, data = request("POST", f"{AUTH}/auth/login", {"email": email, "password": password})
    if code != 200:
        raise RuntimeError(f"login failed for {email}: {code} {data}")
    _TOKEN = data["access_token"]
    return _TOKEN


def checkin(room_type, guest_name, floor_pref=None, proximity_pref=None):
    """POST /checkin."""
    body = {
        "room_type": room_type,
        "guest_name": guest_name,
        "floor_pref": floor_pref,
        "proximity_pref": proximity_pref,
    }
    return request("POST", f"{RECEPTION}/checkin", body)


def checkout(room_no, extras=None):
    """POST /checkout/{room_no}."""
    return request("POST", f"{RECEPTION}/checkout/{room_no}", {"extras": extras or []})


def get_rooms():
    """GET /rooms -> list of room dicts."""
    return request("GET", f"{RECEPTION}/rooms")[1]["rooms"]


def clean_room(room_no):
    """POST /clean/{room_no}."""
    return request("POST", f"{HOUSEKEEPING}/clean/{room_no}")


def get_queue():
    """GET /queue -> list of room numbers."""
    return request("GET", f"{HOUSEKEEPING}/queue")[1]["queue"]


def place_order(room_no, items):
    """POST /order."""
    return request("POST", f"{ROOMSERVICE}/order", {"room_no": room_no, "items": items})


def advance_order(order_id):
    """POST /order/{order_id}/advance."""
    return request("POST", f"{ROOMSERVICE}/order/{order_id}/advance")


def report_issue(room_no, urgency):
    """POST /report."""
    return request("POST", f"{MAINTENANCE}/report", {"room_no": room_no, "urgency": urgency})


def resolve_issue(issue_id):
    """POST /resolve/{issue_id}."""
    return request("POST", f"{MAINTENANCE}/resolve/{issue_id}")


def get_issues():
    """GET /issues -> list of open issue dicts."""
    return request("GET", f"{MAINTENANCE}/issues")[1]["issues"]


# ---------------------------------------------------------------------------
# Output + polling helpers
# ---------------------------------------------------------------------------
def header(code, title):
    """Print a scenario header banner."""
    print("\n" + "=" * 72)
    print(f"{code}: {title}")
    print("=" * 72)


def check(code, ok, message):
    """Record and print a PASS/FAIL verdict for a scenario."""
    (_PASS if ok else _FAIL).append(code)
    print(f"RESULT [{code}]: {'PASS' if ok else 'FAIL'} — {message}")


def room_status(room_no):
    """Return the current status string of a room (or None)."""
    return next((r["status"] for r in get_rooms() if r["room_no"] == room_no), None)


def poll(predicate, timeout=6.0, interval=0.2):
    """Repeatedly call ``predicate`` until it returns truthy or time runs out."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def wait_for_ready(timeout=40.0):
    """Wait for auth, log in (superadmin), then wait for each token-gated service."""
    deadline = time.time() + timeout
    while time.time() < deadline:  # auth first (login is needed for the rest)
        try:
            if request("GET", f"{AUTH}/health")[0] == 200:
                break
        except OSError:
            pass
        time.sleep(0.3)
    login()  # superadmin -> wildcard permissions
    endpoints = [
        f"{RECEPTION}/rooms",
        f"{HOUSEKEEPING}/queue",
        f"{ROOMSERVICE}/orders",
        f"{MAINTENANCE}/issues",
    ]
    for url in endpoints:
        while time.time() < deadline:
            try:
                if request("GET", url)[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.3)
        else:
            raise RuntimeError(f"Service not ready: {url}")


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------
def ts01_checkin():
    """TS-01: check-in (floor 3 pref, double) -> longest-clean double, OCCUPIED."""
    header("TS-01", "Check-in (floor-3 pref, double) -> longest-clean double")
    doubles = [r for r in get_rooms() if r["room_type"] == "double" and r["status"] == "clean"]
    # Mirror reception's floor preference: prefer floor 3, fall back to all doubles.
    floor3 = [r for r in doubles if r["floor"] == 3]
    pool = floor3 if floor3 else doubles
    expected = min(pool, key=lambda r: r["last_cleaned_at"])["room_no"]
    code, data = checkin("double", "Alice Walker", floor_pref=3)
    assigned = data.get("room_no")
    occupied = room_status(assigned) == "occupied"
    print(
        f"  expected longest-clean double: {expected}, assigned: {assigned}, "
        f"status: {room_status(assigned)}"
    )
    check(
        "TS-01",
        code == 200 and assigned == expected and occupied,
        f"assigned room {assigned} (double), status OCCUPIED",
    )
    return assigned


def ts02_checkout(room_no):
    """TS-02: check-out -> bill computed, DIRTY, room.vacated, cleaning queue."""
    header("TS-02", f"Check-out room {room_no} -> bill, DIRTY, queued for cleaning")
    code, data = checkout(room_no)
    bill = data.get("bill", {})
    queued = poll(lambda: room_no in get_queue())
    dirty = room_status(room_no) == "dirty"
    print(
        f"  bill total: {bill.get('total')}, status: {room_status(room_no)}, "
        f"in cleaning queue: {queued}"
    )
    check(
        "TS-02",
        code == 200 and dirty and queued,
        f"bill={bill.get('total')}, status DIRTY, room {room_no} queued",
    )


def ts03_clean(room_no):
    """TS-03: clean a room -> DIRTY -> CLEANING -> CLEAN, then re-assignable."""
    header("TS-03", f"Clean room {room_no} -> CLEANING -> CLEAN -> re-assignable")
    code, _ = clean_room(room_no)
    saw_cleaning = poll(lambda: room_status(room_no) == "cleaning", timeout=3.0)
    became_clean = poll(lambda: room_status(room_no) == "clean", timeout=6.0)
    print(f"  observed CLEANING: {saw_cleaning}, reached CLEAN: {became_clean}")
    reassigned = became_clean and room_status(room_no) == "clean"
    check(
        "TS-03",
        code == 200 and became_clean,
        f"room {room_no} cycled to CLEAN (re-assignable={reassigned})",
    )


def ts04_order_and_charge():
    """TS-04: order 2 espresso + club sandwich -> DELIVERED, charged to the room bill."""
    header("TS-04", "Order 2 espresso + club sandwich -> DELIVERED, charged to room bill")
    _, guest = checkin("single", "Bob Stone")  # occupy a room so it can be billed
    room_no = guest["room_no"]
    _, order = place_order(room_no, ["espresso", "espresso", "club_sandwich"])  # 4+4+16 = 24
    order_id = order["order"]["order_id"]
    statuses = [order["order"]["status"]]
    for _ in range(3):
        statuses.append(advance_order(order_id)[1]["order"]["status"])
    time.sleep(0.6)  # let order.charged reach Reception
    bill = checkout(room_no)[1]["bill"]
    print(f"  room {room_no}, order {order_id} lifecycle: {statuses}")
    print(f"  service_total billed: {bill['service_total']} (expected 24.0)")
    check(
        "TS-04",
        statuses[-1] == "delivered" and bill["service_total"] == 24.0,
        f"order DELIVERED, {bill['service_total']} charged to room {room_no}",
    )


def ts05_maintenance():
    """TS-05: critical issue -> front of queue, assigned to a tech, then resolved."""
    header("TS-05", "Critical maintenance (broken shower) -> assigned -> resolved")
    code, data = report_issue(105, "critical")
    assignment = data.get("assignment")
    issue_id = data["issue"]["issue_id"]
    assigned = assignment is not None and assignment["issue_id"] == issue_id
    rcode, _ = resolve_issue(issue_id)
    gone = poll(lambda: all(i["issue_id"] != issue_id for i in get_issues()), timeout=3.0)
    tech = assignment["technician_name"] if assignment else None
    print(f"  issue {issue_id} priority {data['issue']['priority']}, assigned to: {tech}")
    check(
        "TS-05",
        code == 200 and assigned and rcode == 200 and gone,
        f"critical {issue_id} assigned to {tech}, then resolved",
    )


def ts06_concurrent_checkin():
    """TS-06: two simultaneous same-type check-ins -> two different rooms."""
    header("TS-06", "Two concurrent suite check-ins -> different rooms, no double-book")
    results = []
    lock = threading.Lock()

    def worker(name):
        code, data = checkin("suite", name)
        with lock:
            results.append((code, data.get("room_no")))

    names = ["Grace Hopper", "Ada Lovelace"]
    threads = [threading.Thread(target=worker, args=(name,)) for name in names]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    rooms = [room for code, room in results if code == 200]
    distinct = len(rooms) == 2 and len(set(rooms)) == 2
    print(f"  results: {results}")
    check("TS-06", distinct, f"assigned distinct rooms {rooms} (no room double-booked)")


def ts07_no_availability():
    """TS-07: all rooms of a type taken -> 'no room available', no crash."""
    header("TS-07", "Exhaust accessible rooms -> 'no room available', stays up")
    accessible = [
        r["room_no"]
        for r in get_rooms()
        if r["room_type"] == "accessible" and r["status"] == "clean"
    ]
    for _ in accessible:  # occupy every remaining clean accessible room
        checkin("accessible", "Filler Guest")
    code, data = checkin("accessible", "Late Guest")
    still_up = request("GET", f"{RECEPTION}/rooms")[0] == 200  # system still responds
    print(f"  overflow check-in -> {code}: {data.get('error')}")
    check(
        "TS-07",
        code == 409 and "available" in data.get("error", "") and still_up,
        "rejected with 'no room available'; system stayed up",
    )


def ts08_invalid_room():
    """TS-08: invalid room number -> validation error, no crash, stays stable."""
    header("TS-08", "Invalid room number -> validation error, system stable")
    code, data = checkout(99999)
    stable = request("GET", f"{RECEPTION}/rooms")[0] == 200
    print(f"  checkout/99999 -> {code}: {data.get('error')}; system stable: {stable}")
    check(
        "TS-08",
        code in (400, 404) and not data.get("ok", True) and stable,
        "invalid room rejected safely; system remained stable",
    )


def ts09_rbac():
    """TS-09: fine-grained RBAC — a housekeeper is denied reception, allowed housekeeping."""
    header("TS-09", "Fine-grained RBAC: housekeeper denied reception, allowed housekeeping")
    login("cleaner@hotelos.dev", "Cleaner!2026")  # role: housekeeper
    denied, _ = checkin("single", "RBAC Probe")  # needs frontdesk:create
    allowed, _ = request("GET", f"{HOUSEKEEPING}/queue")  # needs housekeeping:view
    login()  # restore superadmin
    print(
        f"  housekeeper -> reception checkin: {denied} (expect 403), "
        f"housekeeping queue: {allowed} (expect 200)"
    )
    check(
        "TS-09",
        denied == 403 and allowed == 200,
        "housekeeper blocked from reception, allowed in housekeeping",
    )


def main():
    """Run TS-01 … TS-09 in order and print a final summary."""
    print("Waiting for the HotelOS stack to become ready ...")
    wait_for_ready()
    print("Stack ready. Running scenarios.\n")

    room = ts01_checkin()
    ts02_checkout(room)
    ts03_clean(room)
    ts04_order_and_charge()
    ts05_maintenance()
    ts06_concurrent_checkin()
    ts07_no_availability()
    ts08_invalid_room()
    ts09_rbac()

    print("\n" + "=" * 72)
    print(f"SUMMARY: {len(_PASS)} passed, {len(_FAIL)} failed")
    if _FAIL:
        print("  failed:", ", ".join(_FAIL))
    print("=" * 72)


if __name__ == "__main__":
    main()
