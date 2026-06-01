# HotelOS

A real-time hotel management system written in **Python 3.11**.

## Project goal

HotelOS coordinates the day-to-day operations of a hotel — reservations,
housekeeping, room service, and billing — and surfaces everything live on a web
dashboard. Services communicate asynchronously through a **custom, in-house
message broker** (no external broker library such as RabbitMQ/Kafka is used).

## Architecture (5 services + 1 broker)

```
                        +------------------+
                        |   Broker (9000)  |
                        |  custom pub/sub  |
                        +--------+---------+
                                 |
   +-------------+-------------+-+-----------+-------------+
   |             |             |             |             |
Reservation  Housekeeping  Room service   Billing      Dashboard
  (9001)        (9002)        (9003)        (9004)        (9005)
```

- **Broker** — custom publish/subscribe message broker built from scratch on raw
  sockets/asyncio. Routes events between every service. Listens on `BROKER_PORT`.
- **Reservation service** — manages bookings and room assignments.
- **Housekeeping service** — tracks room states (clean, dirty, cleaning,
  maintenance, occupied) and cleaning urgency.
- **Room service** — handles food/menu orders through their lifecycle
  (received → preparing → delivering → delivered).
- **Billing service** — aggregates room charges, menu orders, and service fees
  (minibar, laundry, spa, late checkout) into guest invoices.
- **Dashboard** — FastAPI + WebSocket UI that streams live state to operators.

Each service is independent and talks **only** to the broker, never directly to
another service.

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
├── common/            # Shared code; constants.py is the single source of truth
├── broker/            # Custom message broker
├── services/          # The five microservices
├── dashboard/         # Web dashboard
│   └── static/        # Front-end assets (JS/CSS/HTML)
├── tests/             # Test suite
├── requirements.txt   # fastapi, uvicorn[standard], websockets, pydantic
├── .flake8            # Lint config (max-line-length = 100)
├── pyproject.toml     # black config (line-length = 100)
├── CLAUDE.md          # This file — context for all future work
└── README.md          # User-facing docs
```
