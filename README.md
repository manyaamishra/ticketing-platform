# Ticketing Platform

High-demand ticket booking backend: no double bookings, graceful degradation. FastAPI, PostgreSQL, Redis, Docker.

Design docs: [`docs/design.md`](docs/design.md)

## Run with Docker (one command)
```bash
docker compose up --build
```
- API docs (Swagger): http://localhost:8000/docs
- Health: http://localhost:8000/health
- Seeded admin: `admin@ticketing.local` / `Admin@12345` (change via env vars)

## Run locally (without the API container)
```bash
docker compose up -d postgres redis
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

## Tests
```bash
pytest -q          # uses in-memory SQLite, no Docker needed
```

## Try the auth flow
```bash
curl -X POST localhost:8000/auth/register -H "Content-Type: application/json" \
  -d '{"email":"me@test.com","password":"password123"}'

curl -X POST localhost:8000/auth/login -d "username=me@test.com&password=password123"

curl localhost:8000/users/me -H "Authorization: Bearer <TOKEN>"
curl -i localhost:8000/admin/ping -H "Authorization: Bearer <USER_TOKEN>"     # 403
```

## Try the Day 2 flow
Easiest: open http://localhost:8000/docs, click **Authorize**, log in as the admin, and run the requests in this order.
```bash
# as ADMIN: venue -> event -> seat grid (prices are in paise: 75000 = Rs 750)
curl -X POST localhost:8000/venues -H "Authorization: Bearer <ADMIN_TOKEN>" -H "Content-Type: application/json" \
  -d '{"name":"Palace Grounds","city":"Bengaluru","capacity":500}'
curl -X POST localhost:8000/events -H "Authorization: Bearer <ADMIN_TOKEN>" -H "Content-Type: application/json" \
  -d '{"venue_id":1,"name":"Rock Night","category":"music","starts_at":"2027-02-14T19:00:00+05:30","base_price":75000}'
curl -X POST localhost:8000/events/1/seats -H "Authorization: Bearer <ADMIN_TOKEN>" -H "Content-Type: application/json" \
  -d '{"rows":["A","B","C"],"seats_per_row":10}'

# anyone: search, paginate, see seats
curl "localhost:8000/events?city=bengaluru&category=music&sort=-price&page=1&size=10"
curl "localhost:8000/events/1/seats?status=AVAILABLE"

# as USER: book (holds the seat for 10 minutes), list, cancel
curl -X POST localhost:8000/bookings -H "Authorization: Bearer <USER_TOKEN>" \
  -H "Content-Type: application/json" -H "Idempotency-Key: my-unique-key-123" -d '{"seat_id":1}'
curl localhost:8000/bookings/me -H "Authorization: Bearer <USER_TOKEN>"
curl -X POST localhost:8000/bookings/1/cancel -H "Authorization: Bearer <USER_TOKEN>"
```
What each endpoint does and why: [`docs/day2.md`](docs/day2.md)

## Migrations
```bash
alembic upgrade head                       # apply
alembic revision --autogenerate -m "msg"   # after changing models
alembic check                              # fails if models and migrations disagree
```

## Project layout
```
app/
  routers/        HTTP endpoints (controllers)
  services/       business logic
  repositories/   database queries
  models/         SQLAlchemy tables
  schemas/        request/response objects (Pydantic)
  core/           config, security (JWT, bcrypt), errors, dependencies
alembic/          database migrations
tests/
docs/design.md
```

## Status
- [x] Day 1: design, schema, JWT auth with USER/ADMIN roles
- [x] Day 2: events/bookings CRUD, search, pagination
- [ ] Day 3: concurrency (row locks), Redis holds and cache
- [ ] Day 4: async confirmations, rate limiting
- [ ] Day 5: tests, CI, structured logging
- [ ] Day 6: Locust load test, Redis chaos demo
