import os

# Must run before `app` is imported: app/db/session.py builds its engine at import time,
# and a Postgres URL would load the psycopg driver even though tests only use SQLite.
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.seed import seed_admin


@pytest.fixture()
def db_session():
    """Fresh in-memory SQLite database for every test (fast; no Docker needed)."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as session:
        yield session
    engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    seed_admin(db_session)
    # no `with`: skips the lifespan, which would try to reach the real database
    yield TestClient(app)
    app.dependency_overrides.clear()


def register(client, email="user@test.com", password="password123"):
    return client.post("/auth/register", json={"email": email, "password": password})


def login(client, email, password):
    # OAuth2 form login: the field is called "username" but holds the email
    return client.post("/auth/login", data={"username": email, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client):
    return bearer(login(client, "admin@ticketing.local", "Admin@12345").json()["access_token"])


@pytest.fixture()
def user_headers(client):
    return bearer(register(client).json()["access_token"])


@pytest.fixture()
def other_user_headers(client):
    return bearer(register(client, email="other@test.com").json()["access_token"])


def future(days: int = 30, hour: int = 18) -> str:
    """ISO timestamp `days` from now, so tests never go stale as the calendar moves on."""
    from datetime import datetime, timedelta, timezone
    d = datetime.now(timezone.utc) + timedelta(days=days)
    return d.replace(hour=hour, minute=0, second=0, microsecond=0).isoformat()


def make_venue(client, headers, name="Main Hall", city="Bengaluru", capacity=100):
    r = client.post("/venues", json={"name": name, "city": city, "capacity": capacity},
                    headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def make_event(client, headers, venue_id, name="Fest Night", category="music", days=30,
               base_price=50000):
    r = client.post("/events", json={"venue_id": venue_id, "name": name, "category": category,
                                     "starts_at": future(days), "base_price": base_price},
                    headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def make_seats(client, headers, event_id, rows=("A",), per_row=3, price=None):
    body = {"rows": list(rows), "seats_per_row": per_row}
    if price is not None:
        body["price"] = price
    r = client.post(f"/events/{event_id}/seats", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return client.get(f"/events/{event_id}/seats").json()
