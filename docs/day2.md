# Day 2: Events, seats, bookings, search and pagination

## What was built
| Area | Endpoints | Who |
|---|---|---|
| Venues | create, list (filter by city), get, PATCH, delete | write: ADMIN, read: anyone |
| Events | create, search, get (with seat counts), PATCH, delete | write: ADMIN, read: anyone |
| Seats | generate a grid (`rows` x `seats_per_row`), list (filter by status) | write: ADMIN, read: anyone |
| Bookings | book a seat, my bookings, get one, cancel | logged-in user (admins can see/cancel any) |

No database migration was needed: Day 1 already designed all the tables. Day 2 adds the
layers on top of them.

## How a request flows
```
HTTP request
  -> router      (app/routers/*.py)        parse input, check role, pick status code
  -> service     (app/services/*.py)       business rules, decides when to commit
  -> repository  (app/repositories/*.py)   SQL queries only
  -> PostgreSQL
```
Each layer has one job. That is what lets Day 3 change *how* a seat is locked (repository and
service) without touching the API (router) at all.

## Key ideas, and why

**1. Pagination.** Every list returns `{items, total, page, size, pages}`. `size` is capped at
100 so nobody can ask for a million rows. Results always end with `ORDER BY ..., id` because
without a unique tie-breaker, two events with the same start time can swap between pages and a
user would see one twice and miss another.

**2. Search.** Filters are added to the query only when given (`city`, `category`, `q`,
`date_from`, `date_to`). City lives on `venues`, so searching by city is a JOIN. Without
`date_from`, only upcoming events are shown. `q` escapes `%` and `_` so they are matched as text.

**3. Sorting is whitelisted.** `?sort=` must be one of `starts_at, -starts_at, price, -price,
name`. The client never sends a column name that goes into SQL, so there is no injection risk.

**4. PATCH, not PUT.** Admins send only the fields they change (`exclude_unset=True`). Required
fields cannot be set to null.

**5. Booking = hold.** `POST /bookings` creates a `PENDING` booking with `expires_at = now + 10
min` and marks the seat `HELD`, in one transaction (both happen or neither does). Payment will
move it to PAID, then CONFIRMED.

**6. No double booking, even on Day 2.** The service checks `seat.status == AVAILABLE`, but two
requests can pass that check at the same instant. The partial unique index
`uq_active_booking_per_seat` (from Day 1) makes the database reject the second insert; we
catch the `IntegrityError` and return `409 SEAT_UNAVAILABLE`. Day 3 adds `SELECT ... FOR
UPDATE` so requests queue in order instead of one failing at commit.

**7. Idempotency-Key.** On a bad network the client may retry. Sending the same key returns the
original booking (`200`) instead of creating a second one. Reusing a key for a different seat is
`409`. The key column is UNIQUE, so even two simultaneous retries can't both insert.

**8. Expired holds.** If nobody pays within 10 minutes the booking becomes `CANCELLED` and the
seat `AVAILABLE` again. Day 2 does this lazily (whenever seats or bookings are read or booked).
Day 3 uses Redis TTL keys and Day 4 a background job.

**9. 404 instead of 403** for someone else's booking, so an attacker can't learn which booking
ids exist.

**10. Data integrity rules.** Seats can't exceed venue capacity; capacity can't shrink below an
event's seats; a venue with events or an event with bookings can't be deleted (that would erase
people's history).

## Tests
`tests/test_catalog.py` (permissions, CRUD, search, date ranges, sorting, pagination, seat
grids, capacity) and `tests/test_bookings.py` (booking, double booking, idempotency, privacy,
cancel, expiry). Run `pytest -q`.

## Interview questions you can now answer
- Offset vs cursor pagination: trade-offs? Why do you need a tie-breaker in ORDER BY?
- How do you stop two users booking the same seat? What if your app check has a race?
- What is an idempotency key and where is it stored?
- PUT vs PATCH?
- Why return 404 instead of 403 for another user's resource?
- What is the N+1 query problem? (see `joinedload` in `booking_repo.py`)
- Why are prices integers?
