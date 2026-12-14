from tests.conftest import login, register


def test_register_returns_token_and_user_role(client):
    r = register(client)
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "USER"
    assert body["access_token"]


def test_duplicate_email_is_409_with_standard_error_format(client):
    register(client)
    r = register(client, email="USER@test.com")   # emails are case-insensitive
    assert r.status_code == 409
    body = r.json()
    assert body["error"] == "EMAIL_TAKEN"
    assert set(body) == {"timestamp", "status", "error", "message", "path"}


def test_short_password_is_400(client):
    r = register(client, password="short")
    assert r.status_code == 400
    assert r.json()["error"] == "VALIDATION_FAILED"


def test_bad_email_is_400(client):
    assert register(client, email="not-an-email").status_code == 400


def test_login_success_and_wrong_password(client):
    register(client)
    assert login(client, "user@test.com", "password123").status_code == 200
    bad = login(client, "user@test.com", "wrong-password")
    assert bad.status_code == 401
    assert bad.json()["error"] == "INVALID_CREDENTIALS"


def test_unknown_email_gives_same_error_as_wrong_password(client):
    register(client)
    a = login(client, "nobody@test.com", "password123").json()
    b = login(client, "user@test.com", "wrong-password").json()
    assert a["error"] == b["error"] and a["message"] == b["message"]


def test_me_requires_token(client):
    r = client.get("/users/me")
    assert r.status_code == 401


def test_me_with_token(client):
    token = register(client).json()["access_token"]
    r = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == "user@test.com"


def test_garbage_token_is_401(client):
    r = client.get("/users/me", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401


def test_user_cannot_reach_admin_route(client):
    token = register(client).json()["access_token"]
    r = client.get("/admin/ping", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_seeded_admin_can_reach_admin_route(client):
    token = login(client, "admin@ticketing.local", "Admin@12345").json()["access_token"]
    r = client.get("/admin/ping", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
