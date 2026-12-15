"""Day 2: booking a seat, idempotent retries, holds that expire, cancelling."""
from datetime import timedelta

from app.models import Booking
from app.schemas.common import utcnow
from tests.conftest import make_event, make_seats, make_venue


def _seat(client, admin_headers, per_row=3):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"])
    seats = make_seats(client, admin_headers, event["id"], per_row=per_row)
    return event, seats[0]


def _book(client, headers, seat_id, key=None):
    extra = {"Idempotency-Key": key} if key else {}
    return client.post("/bookings", json={"seat_id": seat_id}, headers={**headers, **extra})


def test_booking_requires_login(client, admin_headers):
    _, seat = _seat(client, admin_headers)
    assert client.post("/bookings", json={"seat_id": seat["id"]}).status_code == 401


def test_book_a_seat(client, admin_headers, user_headers):
    event, seat = _seat(client, admin_headers)
    r = _book(client, user_headers, seat["id"])
    assert r.status_code == 201
    b = r.json()
    assert b["status"] == "PENDING" and b["seat_label"] == "A1"
    assert b["event_name"] == "Fest Night" and b["price"] == 50000
    assert b["expires_at"] is not None

    seats = {s["label"]: s["status"] for s in client.get(f"/events/{event['id']}/seats").json()}
    assert seats["A1"] == "HELD"
    assert client.get(f"/events/{event['id']}").json()["seats_available"] == 2


def test_same_seat_cannot_be_booked_twice(client, admin_headers, user_headers,
                                          other_user_headers):
    _, seat = _seat(client, admin_headers)
    assert _book(client, user_headers, seat["id"]).status_code == 201
    r = _book(client, other_user_headers, seat["id"])
    assert r.status_code == 409 and r.json()["error"] == "SEAT_UNAVAILABLE"


def test_unknown_seat_is_404(client, user_headers):
    r = _book(client, user_headers, 12345)
    assert r.status_code == 404 and r.json()["error"] == "SEAT_NOT_FOUND"


def test_idempotency_key_replay_returns_same_booking(client, admin_headers, user_headers):
    _, seat = _seat(client, admin_headers)
    first = _book(client, user_headers, seat["id"], key="retry-key-123")
    again = _book(client, user_headers, seat["id"], key="retry-key-123")
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    assert client.get("/bookings/me", headers=user_headers).json()["total"] == 1


def test_idempotency_key_cannot_be_reused_for_another_seat(client, admin_headers, user_headers):
    event, seat = _seat(client, admin_headers)
    seats = client.get(f"/events/{event['id']}/seats").json()
    _book(client, user_headers, seat["id"], key="retry-key-123")
    r = _book(client, user_headers, seats[1]["id"], key="retry-key-123")
    assert r.status_code == 409 and r.json()["error"] == "IDEMPOTENCY_KEY_REUSED"


def test_my_bookings_lists_only_mine_newest_first(client, admin_headers, user_headers,
                                                  other_user_headers):
    event, _ = _seat(client, admin_headers)
    seats = client.get(f"/events/{event['id']}/seats").json()
    _book(client, user_headers, seats[0]["id"])
    _book(client, user_headers, seats[1]["id"])
    _book(client, other_user_headers, seats[2]["id"])

    mine = client.get("/bookings/me", headers=user_headers).json()
    assert mine["total"] == 2
    assert [b["seat_label"] for b in mine["items"]] == ["A2", "A1"]


def test_cannot_see_someone_elses_booking_but_admin_can(client, admin_headers, user_headers,
                                                        other_user_headers):
    _, seat = _seat(client, admin_headers)
    booking_id = _book(client, user_headers, seat["id"]).json()["id"]
    assert client.get(f"/bookings/{booking_id}", headers=user_headers).status_code == 200
    r = client.get(f"/bookings/{booking_id}", headers=other_user_headers)
    assert r.status_code == 404   # 404, not 403: don't reveal that it exists
    assert client.get(f"/bookings/{booking_id}", headers=admin_headers).status_code == 200


def test_cancel_frees_the_seat(client, admin_headers, user_headers, other_user_headers):
    _, seat = _seat(client, admin_headers)
    booking_id = _book(client, user_headers, seat["id"]).json()["id"]

    assert client.post(f"/bookings/{booking_id}/cancel",
                       headers=other_user_headers).status_code == 404
    r = client.post(f"/bookings/{booking_id}/cancel", headers=user_headers)
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    # cancelling again is harmless
    assert client.post(f"/bookings/{booking_id}/cancel", headers=user_headers).status_code == 200
    # and someone else can now book it
    assert _book(client, other_user_headers, seat["id"]).status_code == 201


def test_expired_hold_releases_the_seat(client, db_session, admin_headers, user_headers,
                                        other_user_headers):
    event, seat = _seat(client, admin_headers)
    booking_id = _book(client, user_headers, seat["id"]).json()["id"]

    # Pretend 10 minutes passed without payment
    db_session.get(Booking, booking_id).expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()

    assert client.get(f"/events/{event['id']}").json()["seats_available"] == 3
    assert _book(client, other_user_headers, seat["id"]).status_code == 201
    mine = client.get(f"/bookings/{booking_id}", headers=user_headers).json()
    assert mine["status"] == "CANCELLED"


def test_filter_my_bookings_by_status(client, admin_headers, user_headers):
    event, _ = _seat(client, admin_headers)
    seats = client.get(f"/events/{event['id']}/seats").json()
    first = _book(client, user_headers, seats[0]["id"]).json()["id"]
    _book(client, user_headers, seats[1]["id"])
    client.post(f"/bookings/{first}/cancel", headers=user_headers)

    r = client.get("/bookings/me", params={"status": "CANCELLED"}, headers=user_headers).json()
    assert r["total"] == 1 and r["items"][0]["id"] == first


def test_event_with_bookings_cannot_be_deleted(client, admin_headers, user_headers):
    event, seat = _seat(client, admin_headers)
    _book(client, user_headers, seat["id"])
    r = client.delete(f"/events/{event['id']}", headers=admin_headers)
    assert r.status_code == 409 and r.json()["error"] == "EVENT_HAS_BOOKINGS"
