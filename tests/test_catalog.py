"""Day 2: venues, events (search + pagination) and seats."""
from tests.conftest import future, make_event, make_seats, make_venue


# ---------- permissions ----------
def test_only_admin_can_create_venue(client, user_headers):
    body = {"name": "Hall", "city": "Pune", "capacity": 10}
    assert client.post("/venues", json=body).status_code == 401
    assert client.post("/venues", json=body, headers=user_headers).status_code == 403


def test_reads_are_public(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"])
    assert client.get("/venues").status_code == 200
    assert client.get(f"/events/{event['id']}").status_code == 200
    assert client.get(f"/events/{event['id']}/seats").status_code == 200


# ---------- venues ----------
def test_venue_crud(client, admin_headers):
    venue = make_venue(client, admin_headers, name="  Main Hall  ")
    assert venue["name"] == "Main Hall"   # whitespace stripped

    r = client.patch(f"/venues/{venue['id']}", json={"capacity": 500}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["capacity"] == 500 and r.json()["name"] == "Main Hall"   # rest untouched

    assert client.delete(f"/venues/{venue['id']}", headers=admin_headers).status_code == 204
    r = client.get(f"/venues/{venue['id']}")
    assert r.status_code == 404 and r.json()["error"] == "VENUE_NOT_FOUND"


def test_venue_list_filters_by_city_case_insensitively(client, admin_headers):
    make_venue(client, admin_headers, name="A", city="Mumbai")
    make_venue(client, admin_headers, name="B", city="Pune")
    r = client.get("/venues", params={"city": "mumbai"}).json()
    assert r["total"] == 1 and r["items"][0]["city"] == "Mumbai"


def test_cannot_delete_venue_with_events(client, admin_headers):
    venue = make_venue(client, admin_headers)
    make_event(client, admin_headers, venue["id"])
    r = client.delete(f"/venues/{venue['id']}", headers=admin_headers)
    assert r.status_code == 409 and r.json()["error"] == "VENUE_HAS_EVENTS"


def test_venue_capacity_cannot_drop_below_existing_seats(client, admin_headers):
    venue = make_venue(client, admin_headers, capacity=10)
    event = make_event(client, admin_headers, venue["id"])
    make_seats(client, admin_headers, event["id"], per_row=5)
    r = client.patch(f"/venues/{venue['id']}", json={"capacity": 4}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["error"] == "CAPACITY_TOO_SMALL"


def test_patch_cannot_null_a_required_field(client, admin_headers):
    venue = make_venue(client, admin_headers)
    r = client.patch(f"/venues/{venue['id']}", json={"name": None}, headers=admin_headers)
    assert r.status_code == 400


def test_bad_venue_input_is_400(client, admin_headers):
    r = client.post("/venues", json={"name": "X", "city": "Y", "capacity": 0},
                    headers=admin_headers)
    assert r.status_code == 400 and r.json()["error"] == "VALIDATION_FAILED"


# ---------- events ----------
def test_create_event_returns_venue_and_lowercase_category(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"], category="  Music ")
    assert event["category"] == "music"
    assert event["venue"]["city"] == "Bengaluru"


def test_event_needs_existing_venue_and_future_start(client, admin_headers):
    r = client.post("/events", json={"venue_id": 999, "name": "X", "category": "c",
                                     "starts_at": future(), "base_price": 0},
                    headers=admin_headers)
    assert r.status_code == 404 and r.json()["error"] == "VENUE_NOT_FOUND"

    venue = make_venue(client, admin_headers)
    r = client.post("/events", json={"venue_id": venue["id"], "name": "X", "category": "c",
                                     "starts_at": "2020-01-01T10:00:00Z", "base_price": 0},
                    headers=admin_headers)
    assert r.status_code == 400 and r.json()["error"] == "INVALID_START_TIME"


def test_negative_price_is_rejected(client, admin_headers):
    venue = make_venue(client, admin_headers)
    r = client.post("/events", json={"venue_id": venue["id"], "name": "X", "category": "c",
                                     "starts_at": future(), "base_price": -1},
                    headers=admin_headers)
    assert r.status_code == 400


def test_update_and_delete_event(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"])
    r = client.patch(f"/events/{event['id']}", json={"name": "Renamed", "base_price": 1},
                     headers=admin_headers)
    assert r.status_code == 200 and r.json()["name"] == "Renamed"

    make_seats(client, admin_headers, event["id"])
    assert client.delete(f"/events/{event['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/events/{event['id']}").status_code == 404


# ---------- search + pagination ----------
def _catalog(client, admin_headers):
    blr = make_venue(client, admin_headers, name="BLR Arena", city="Bengaluru")
    mum = make_venue(client, admin_headers, name="Mumbai Dome", city="Mumbai")
    make_event(client, admin_headers, blr["id"], name="Rock Night", category="music", days=5,
               base_price=90000)
    make_event(client, admin_headers, blr["id"], name="Comedy Hour", category="comedy",
               days=10, base_price=30000)
    make_event(client, admin_headers, mum["id"], name="Jazz Evening", category="music",
               days=20, base_price=60000)


def test_search_filters(client, admin_headers):
    _catalog(client, admin_headers)
    by_city = client.get("/events", params={"city": "BENGALURU"}).json()
    assert {e["name"] for e in by_city["items"]} == {"Rock Night", "Comedy Hour"}

    music = client.get("/events", params={"category": "music"}).json()
    assert music["total"] == 2

    both = client.get("/events", params={"city": "bengaluru", "category": "music"}).json()
    assert [e["name"] for e in both["items"]] == ["Rock Night"]

    text = client.get("/events", params={"q": "jazz"}).json()
    assert [e["name"] for e in text["items"]] == ["Jazz Evening"]


def test_search_by_date_range(client, admin_headers):
    _catalog(client, admin_headers)
    day_from = future(days=8)[:10]
    day_to = future(days=15)[:10]
    r = client.get("/events", params={"date_from": day_from, "date_to": day_to}).json()
    assert [e["name"] for e in r["items"]] == ["Comedy Hour"]


def test_reversed_date_range_is_400(client):
    r = client.get("/events", params={"date_from": "2030-01-10", "date_to": "2030-01-01"})
    assert r.status_code == 400


def test_like_wildcards_are_treated_as_text(client, admin_headers):
    _catalog(client, admin_headers)
    assert client.get("/events", params={"q": "%"}).json()["total"] == 0


def test_sorting(client, admin_headers):
    _catalog(client, admin_headers)
    names = lambda s: [e["name"] for e in client.get("/events", params={"sort": s}).json()["items"]]
    assert names("starts_at") == ["Rock Night", "Comedy Hour", "Jazz Evening"]
    assert names("-price") == ["Rock Night", "Jazz Evening", "Comedy Hour"]
    assert client.get("/events", params={"sort": "venue_id; DROP TABLE"}).status_code == 400


def test_pagination(client, admin_headers):
    venue = make_venue(client, admin_headers)
    for i in range(5):
        make_event(client, admin_headers, venue["id"], name=f"Show {i}", days=i + 1)

    p1 = client.get("/events", params={"size": 2, "page": 1}).json()
    p3 = client.get("/events", params={"size": 2, "page": 3}).json()
    assert p1["total"] == 5 and p1["pages"] == 3
    assert [e["name"] for e in p1["items"]] == ["Show 0", "Show 1"]
    assert [e["name"] for e in p3["items"]] == ["Show 4"]
    assert client.get("/events", params={"size": 2, "page": 9}).json()["items"] == []
    assert client.get("/events", params={"size": 1000}).status_code == 400
    assert client.get("/events", params={"page": 0}).status_code == 400


# ---------- seats ----------
def test_seat_grid_creation_and_order(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"], base_price=42000)
    seats = make_seats(client, admin_headers, event["id"], rows=("a", "B"), per_row=10)
    labels = [s["label"] for s in seats]
    assert len(seats) == 20
    assert labels[:3] == ["A1", "A2", "A3"] and "A10" in labels and "B10" in labels
    assert all(s["price"] == 42000 and s["status"] == "AVAILABLE" for s in seats)

    detail = client.get(f"/events/{event['id']}").json()
    assert detail["seats_total"] == 20 and detail["seats_available"] == 20


def test_custom_seat_price(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"])
    seats = make_seats(client, admin_headers, event["id"], rows=("VIP",), per_row=2, price=99900)
    assert {s["price"] for s in seats} == {99900}


def test_duplicate_seats_are_409(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"])
    make_seats(client, admin_headers, event["id"], rows=("A",), per_row=3)
    r = client.post(f"/events/{event['id']}/seats", json={"rows": ["A"], "seats_per_row": 5},
                    headers=admin_headers)
    assert r.status_code == 409 and r.json()["error"] == "SEAT_LABEL_EXISTS"


def test_seats_cannot_exceed_venue_capacity(client, admin_headers):
    venue = make_venue(client, admin_headers, capacity=5)
    event = make_event(client, admin_headers, venue["id"])
    r = client.post(f"/events/{event['id']}/seats", json={"rows": ["A"], "seats_per_row": 6},
                    headers=admin_headers)
    assert r.status_code == 409 and r.json()["error"] == "CAPACITY_EXCEEDED"


def test_invalid_row_names_are_400(client, admin_headers):
    venue = make_venue(client, admin_headers)
    event = make_event(client, admin_headers, venue["id"])
    for rows in (["A1"], ["A", "A"], ["ABCD"]):
        r = client.post(f"/events/{event['id']}/seats", json={"rows": rows, "seats_per_row": 1},
                        headers=admin_headers)
        assert r.status_code == 400, rows
