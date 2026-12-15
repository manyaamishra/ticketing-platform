"""Business rules for venues, events and seats (admins write, everyone reads)."""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.errors import ApiException
from app.models import Event, Seat, Venue
from app.models.enums import SeatStatus
from app.repositories import event_repo, seat_repo, venue_repo
from app.repositories.event_repo import EventFilters
from app.schemas.catalog import (EventCreate, EventDetail, EventOut, EventUpdate, SeatsCreate,
                                 SeatsCreated, VenueCreate, VenueOut, VenueUpdate)
from app.schemas.common import Page, PageParams, to_utc, utcnow
from app.services import booking_service


def _no_nulls(changes: dict, *required: str) -> None:
    """PATCH may omit a field, but may not set a required column to null."""
    for field in required:
        if field in changes and changes[field] is None:
            raise ApiException(400, "VALIDATION_FAILED", f"{field} cannot be null")


# ---------- venues ----------
def _venue_or_404(db: Session, venue_id: int) -> Venue:
    venue = venue_repo.get(db, venue_id)
    if venue is None:
        raise ApiException(404, "VENUE_NOT_FOUND", f"Venue {venue_id} not found")
    return venue


def create_venue(db: Session, req: VenueCreate) -> VenueOut:
    venue = Venue(**req.model_dump())
    db.add(venue)
    db.commit()
    return VenueOut.model_validate(venue)


def list_venues(db: Session, city: str | None, params: PageParams) -> Page[VenueOut]:
    items, total = venue_repo.search(db, city, params)
    return Page[VenueOut].build([VenueOut.model_validate(v) for v in items], total, params)


def get_venue(db: Session, venue_id: int) -> VenueOut:
    return VenueOut.model_validate(_venue_or_404(db, venue_id))


def update_venue(db: Session, venue_id: int, req: VenueUpdate) -> VenueOut:
    venue = _venue_or_404(db, venue_id)
    changes = req.model_dump(exclude_unset=True)   # only fields the client actually sent
    _no_nulls(changes, "name", "city", "capacity")
    if "capacity" in changes:
        biggest = venue_repo.largest_event_seat_count(db, venue_id)
        if changes["capacity"] < biggest:
            raise ApiException(409, "CAPACITY_TOO_SMALL",
                               f"An event at this venue already has {biggest} seats")
    for field, value in changes.items():
        setattr(venue, field, value)
    db.commit()
    return VenueOut.model_validate(venue)


def delete_venue(db: Session, venue_id: int) -> None:
    venue = _venue_or_404(db, venue_id)
    if venue_repo.has_events(db, venue_id):
        raise ApiException(409, "VENUE_HAS_EVENTS", "Delete or move this venue's events first")
    db.delete(venue)
    db.commit()


# ---------- events ----------
def _event_or_404(db: Session, event_id: int) -> Event:
    event = event_repo.get(db, event_id)
    if event is None:
        raise ApiException(404, "EVENT_NOT_FOUND", f"Event {event_id} not found")
    return event


def _require_future(starts_at: datetime) -> None:
    if starts_at <= utcnow():
        raise ApiException(400, "INVALID_START_TIME", "starts_at must be in the future")


def create_event(db: Session, req: EventCreate) -> EventOut:
    _venue_or_404(db, req.venue_id)
    _require_future(req.starts_at)
    event = Event(**req.model_dump())
    db.add(event)
    db.commit()
    return EventOut.model_validate(_event_or_404(db, event.id))


def search_events(db: Session, *, city: str | None, category: str | None, q: str | None,
                  date_from: date | None, date_to: date | None, sort: str,
                  params: PageParams) -> Page[EventOut]:
    if date_from and date_to and date_to < date_from:
        raise ApiException(400, "VALIDATION_FAILED", "date_to must not be before date_from")
    # Dates are whole UTC days. With no date_from, show only upcoming events.
    starts_from = (datetime.combine(date_from, time.min, timezone.utc) if date_from
                   else utcnow())
    starts_before = (datetime.combine(date_to + timedelta(days=1), time.min, timezone.utc)
                     if date_to else None)
    filters = EventFilters(city=city, category=category, q=q,
                           starts_from=starts_from, starts_before=starts_before)
    items, total = event_repo.search(db, filters, sort, params)
    return Page[EventOut].build([EventOut.model_validate(e) for e in items], total, params)


def get_event(db: Session, event_id: int) -> EventDetail:
    event = _event_or_404(db, event_id)
    booking_service.release_expired_holds(db, event_id=event_id)
    total, available = event_repo.seat_counts(db, event_id)
    return EventDetail(**EventOut.model_validate(event).model_dump(),
                       seats_total=total, seats_available=available)


def update_event(db: Session, event_id: int, req: EventUpdate) -> EventOut:
    event = _event_or_404(db, event_id)
    changes = req.model_dump(exclude_unset=True)
    _no_nulls(changes, "name", "category", "starts_at", "base_price")
    if "starts_at" in changes:
        _require_future(changes["starts_at"])
    for field, value in changes.items():
        setattr(event, field, value)
    db.commit()
    return EventOut.model_validate(event)


def delete_event(db: Session, event_id: int) -> None:
    event = _event_or_404(db, event_id)
    if event_repo.has_bookings(db, event_id):
        # Deleting would erase people's booking history. Cancellation flow comes later.
        raise ApiException(409, "EVENT_HAS_BOOKINGS", "This event already has bookings")
    seat_repo.delete_for_event(db, event_id)
    db.delete(event)
    db.commit()


# ---------- seats ----------
def add_seats(db: Session, event_id: int, req: SeatsCreate) -> SeatsCreated:
    event = _event_or_404(db, event_id)
    if to_utc(event.starts_at) <= utcnow():
        raise ApiException(409, "EVENT_ALREADY_STARTED", "Cannot add seats to a past event")

    labels = [f"{row}{n}" for row in req.rows for n in range(1, req.seats_per_row + 1)]
    existing = seat_repo.count_for_event(db, event_id)
    if existing + len(labels) > event.venue.capacity:
        raise ApiException(409, "CAPACITY_EXCEEDED",
                           f"Venue capacity is {event.venue.capacity}; event has {existing} "
                           f"seats and you tried to add {len(labels)}")
    clashes = seat_repo.existing_labels(db, event_id, labels)
    if clashes:
        sample = ", ".join(sorted(clashes)[:5])
        raise ApiException(409, "SEAT_LABEL_EXISTS", f"Seats already exist: {sample}")

    price = req.price if req.price is not None else event.base_price
    db.add_all(Seat(event_id=event_id, label=label, price=price) for label in labels)
    db.commit()
    return SeatsCreated(created=len(labels), seats_total=existing + len(labels))


def list_seats(db: Session, event_id: int, status: SeatStatus | None) -> list[Seat]:
    _event_or_404(db, event_id)
    booking_service.release_expired_holds(db, event_id=event_id)
    return seat_repo.list_for_event(db, event_id, status)
