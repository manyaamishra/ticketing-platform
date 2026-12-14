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
