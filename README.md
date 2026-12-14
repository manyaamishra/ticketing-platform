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
- [ ] Day 2: events/bookings CRUD, search, pagination
- [ ] Day 3: concurrency (row locks), Redis holds and cache
- [ ] Day 4: async confirmations, rate limiting
- [ ] Day 5: tests, CI, structured logging
- [ ] Day 6: Locust load test, Redis chaos demo
