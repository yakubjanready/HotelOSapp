# HotelOS

A real-time hotel management system written in **Python 3.11**.

## Project goal

HotelOS coordinates the day-to-day operations of a hotel — reservations,
housekeeping, room service, and billing — and surfaces everything live on a web
dashboard. Services communicate asynchronously through a **custom, in-house
message broker** (no external broker library such as RabbitMQ/Kafka is used).

## Architecture (independent service-per-backend + 1 broker)

Every backend service is its **own deployable backend**: its own folder, its own
`Dockerfile`, its own `requirements.txt`, and its own Docker image
(`hotelos-<name>`). Services do **not** import each other's code — they talk
**only** through the broker (events) and the gateway (HTTP proxy).

They deliberately **share ONE PostgreSQL database**. So the shared library
(`common/`, `domain/`, `auth/models.py`) is bundled into every image to keep the
ORM models and helpers consistent. Infrastructure-only components (the broker and
the one-shot migrate+seed job) use the full `backend/Dockerfile` image.

```
        browser ──HTTP──▶ Gateway (8080) ──proxy──▶ services
                              │                         │
                          Auth (8001)              Broker (9000)  ◀── events ──▶ all
                                                        │
   reception(9001) housekeeping(9002) room-service(9003) billing(9004)
   maintenance(9006) video(9100) concierge(9200) admin(9300) media(9400)
   notifications(worker)   dashboard(8000, WS)
                              │
                  shared PostgreSQL (5432) + Redis (6379)
```

- **Broker** — custom publish/subscribe message broker built from scratch on raw
  sockets/threads. Routes events between every service. Listens on `BROKER_PORT`.
- **Gateway** — single browser entry (BFF): verifies the RS256 JWT and proxies to
  the right service. **Auth** owns users/roles/permissions (RBAC).
- **Reception** — bookings, rooms, guests, check-in/out, billing charges.
- **Housekeeping** — room states (clean/dirty/cleaning/…), cleaning tasks.
- **Room service** — food/menu orders (received → preparing → delivering → done).
- **Billing** — aggregates charges, orders, and service fees into folios.
- **Maintenance / Concierge / Video / Media / Notifications / Admin** — work
  orders, guest requests, WebRTC calls, photo evidence, event-driven alerts, and
  the management console (reports/audit/shifts/leaderboard).
- **Dashboard** — FastAPI + WebSocket UI that streams live state to operators.

Adding a service = new `backend/services/<name>/` folder (`__main__.py` +
`Dockerfile` + `requirements.txt`) + one block in `docker-compose.yml`. Locally,
`python run_all.py` still boots everything as processes (`python -m
services.<name>`).

## Coding standard (PEP 8, strict)

- **Naming**: `snake_case` for functions and variables, `PascalCase` for
  classes, `UPPER_SNAKE_CASE` for constants.
- **Docstrings**: every module, class, and public function has a docstring.
- **Line length**: max **100** characters.
- **Function size**: keep functions small — roughly **40 lines** max; split
  larger ones.
- **No magic numbers/strings**: every named value lives in
  `common/constants.py` and is imported from there.
- **Error handling**: use `try/except` at boundaries (I/O, network, parsing),
  not sprinkled through pure logic. Never use a bare `except:`.
- **Language**: all code comments and docstrings are written in **English**.
- Format with **black** (`line-length = 100`); lint with **flake8** (see
  `.flake8`).

## Folder structure

```
HotelOS/
├── backend/
│   ├── common/            # Shared library; constants.py is the source of truth
│   ├── domain/            # Shared ORM models (one shared database)
│   ├── auth/              # Auth service + auth/models.py (shared by services)
│   ├── gateway/           # API gateway (BFF) — own Dockerfile + requirements
│   ├── broker/            # Custom message broker — own Dockerfile (stdlib only)
│   ├── dashboard/         # Web dashboard — own Dockerfile + requirements
│   ├── services/<name>/   # Each service: __main__.py + Dockerfile + requirements.txt
│   ├── alembic/           # DB migrations (run by the seeder)
│   ├── tests/             # Test suite
│   ├── requirements-base.txt  # Shared-library deps (each service pulls via -r)
│   ├── requirements.txt   # Full deps for the migrate/seed + run_all.py image
│   └── Dockerfile         # Full image — migrations/seed + local all-in-one only
├── frontend/              # Next.js panel
├── infra/                 # Keys, configs
├── docker-compose.yml     # Per-service images (one Dockerfile each)
├── .flake8                # Lint config (max-line-length = 100)
├── pyproject.toml         # black config (line-length = 100)
├── CLAUDE.md              # This file — context for all future work
└── README.md              # User-facing docs
```
