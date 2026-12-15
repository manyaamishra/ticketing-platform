# Ticketing Platform: System Design (v1)

> Goal: sell tickets for high-demand events with **zero double bookings**, and degrade gracefully when parts of the system fail.
> Stack: FastAPI, PostgreSQL, Redis, Docker (+ Celery/RQ on Day 4, Locust on Day 6).

## 1. Requirements

### Functional
- Register / log in (JWT). Roles: `USER`, `ADMIN`.
- Browse events with search (city, date, category) and pagination.
- View an event's seats and their availability.
- Hold a seat for 10 minutes, pay, and receive a confirmation (async).
- Admins create venues, events and seats.

### Non-functional
| Property | Target |
|---|---|
| Correctness | 0 double-booked seats, 0 duplicate charges (hard requirement) |
| Latency | p95 < 300 ms on event list and booking |
| Burst | 10,000 booking attempts in 60 seconds |
| Degradation | If Redis dies, bookings still work (slower), never wrong |

### Out of scope (v1)
Real payment gateway, refunds, seat-selection UI, multi-region.

## 2. Capacity estimation
Assumptions: one hot event, 5,000 seats, 100k registered users.
- 10,000 attempts / 60 s is about 170 req/s average; design for about 850 req/s (5x burst).
- Reads (event list, seat map) are about 10x writes, so about 1,700 req/s peak. That is why listings are cached.
- Storage: 100 events x 5,000 seats = 500k seat rows, about 500k bookings, under 1 GB. Storage is not the problem; **contention on a few rows** is.

## 3. Architecture
```mermaid
flowchart LR
    C[Client / Swagger] --> API[FastAPI API]
    API --> PG[(PostgreSQL<br/>source of truth)]
    API --> R[(Redis<br/>cache, seat holds, rate limits)]
    API -- Day 4 --> Q[[Queue: Celery/RQ on Redis]]
    Q --> W[Worker: confirmation emails]
    W --> PG
```
Rule of thumb: **PostgreSQL is the truth, Redis is an accelerator.** Anything Redis knows can be rebuilt from PostgreSQL.

## 4. Data model
```mermaid
erDiagram
    USERS ||--o{ BOOKINGS : makes
    VENUES ||--o{ EVENTS : hosts
    EVENTS ||--o{ SEATS : has
    SEATS ||--o{ BOOKINGS : "booked by"
    BOOKINGS ||--o{ PAYMENTS : "paid by"
    USERS { bigint id PK
            string email UK
            string password_hash
            string role }
    VENUES { bigint id PK
             string name
             string city
             int capacity }
    EVENTS { bigint id PK
             bigint venue_id FK
             string category
             timestamptz starts_at
             int base_price }
    SEATS { bigint id PK
            bigint event_id FK
            string label
            string status }
    BOOKINGS { bigint id PK
               bigint user_id FK
               bigint seat_id FK
               string status
               string idempotency_key UK
               timestamptz expires_at }
    PAYMENTS { bigint id PK
               bigint booking_id FK
               int amount
               string idempotency_key UK }
```

Why it looks like this:
- **city lives on `venues`**, not `events`: one fact stored once. Event search by city is a join.
- **Money is an integer** (paise). Floats cause rounding errors.
- **Partial unique index** `uq_active_booking_per_seat` on `bookings(seat_id) WHERE status IN ('PENDING','PAID','CONFIRMED')`: the database refuses a second active booking for a seat even if application code has a bug. Cancelled bookings don't count, so a seat can be rebooked.
- **Composite index** `seats(event_id, status)` serves the hottest query: available seats for an event.
- **Unique idempotency keys** on bookings and payments make retries safe at the database level.
- Status columns are VARCHAR + CHECK, not native enums, so adding a state later is an easy migration.

## 5. Booking state machine
```
PENDING --pay ok--> PAID --ticket issued--> CONFIRMED
   |                 |
   +-- hold expires -+--> CANCELLED (seat released)
   +-- pay fails ----+
```

## 6. API (v1)
| Method | Path | Auth | Day |
|---|---|---|---|
| POST | /auth/register | none | 1 |
| POST | /auth/login | none (form: username=email, password) | 1 |
| GET | /users/me | USER+ | 1 |
| GET | /health | none | 1 |
| POST / PATCH / DELETE | /venues, /venues/{id} | ADMIN | 2 |
| GET | /venues?city=&page=&size=, /venues/{id} | none | 2 |
| POST / PATCH / DELETE | /events, /events/{id} | ADMIN | 2 |
| GET | /events?city=&category=&q=&date_from=&date_to=&sort=&page=&size= | none | 2 |
| GET | /events/{id} (includes seats_total, seats_available) | none | 2 |
| POST | /events/{id}/seats (grid: rows x seats_per_row) | ADMIN | 2 |
| GET | /events/{id}/seats?status= | none | 2 |
| POST | /bookings (optional `Idempotency-Key` header) | USER | 2 (locks: 3) |
| GET | /bookings/me?status=&page=&size= | USER | 2 |
| GET | /bookings/{id} | owner or ADMIN | 2 |
| POST | /bookings/{id}/cancel | owner or ADMIN | 2 |

Pagination response on every list: `{"items": [...], "total", "page", "size", "pages"}`.

Error format on every endpoint:
```json
{"timestamp": "...", "status": 409, "error": "SEAT_UNAVAILABLE", "message": "...", "path": "/bookings"}
```

## 7. Trade-off log
| # | Decision | Chosen | Alternative | Why |
|---|---|---|---|---|
| 1 | Source of truth | PostgreSQL | Redis only | Durability; Redis can be lost without losing sales |
| 2 | Stop double booking | `SELECT ... FOR UPDATE` row lock + partial unique index | Optimistic locking (version column) | Under heavy contention on one seat, optimistic retries waste work; a short row lock is simple and predictable. The unique index is the backstop. |
| 3 | Seat holds | Redis key with 10-min TTL, mirrored by `bookings.expires_at` | DB-only | Redis gives fast auto-expiry; the DB copy keeps correctness if Redis dies |
| 4 | Slow work | Queue + worker (Day 4) | Inline in request | Booking stays fast; email failures don't fail sales |
| 5 | Auth | Stateless JWT | Server sessions | No DB hit per request; easy to scale horizontally |
| 6 | Consistency vs availability | Prefer consistency for seats | Prefer availability | Selling a seat twice is worse than a brief error |
| 7 | Schema changes | Alembic migrations | `create_all()` | Versioned, repeatable, reviewable |
| 8 | Pagination | Offset (`page`, `size`) | Cursor / keyset | Simple and lets the UI jump to page N. Cursor is faster on deep pages; revisit if lists grow huge |
| 9 | Partial updates | PATCH with only sent fields | PUT (full replace) | Admin forms usually change one field |
| 10 | Expired holds (Day 2) | Released lazily when seats/bookings are read | Background job | No extra process yet; Day 3 Redis TTL + Day 4 worker replace it |
| 11 | Other users' bookings | 404 | 403 | Doesn't confirm the booking id exists |

(Add a row every time you make a real decision.)

## 8. Failure analysis
| If this fails | Then | Mitigation |
|---|---|---|
| Redis down | No cache, no fast holds | Fall back to DB (`expires_at` + row locks); slower but correct. This is the Day 6 chaos demo. |
| API instance dies | Requests fail on that instance | Run 2+ copies later; health endpoint |
| Worker down | Confirmation emails delayed | Jobs stay queued; booking already succeeded |
| Client retries a request | Risk of duplicates | Idempotency keys |
| Hold expires mid-payment | Seat may go to someone else | Payment checks booking is still PENDING before charging |

## 9. At 100x scale (draft)
Split into booking / payment / notification services, replace the Redis-based queue with Kafka, shard seats by `event_id`, add read replicas, and put a virtual waiting room in front of hot sales.
