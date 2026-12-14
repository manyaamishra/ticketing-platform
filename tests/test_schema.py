"""Proves the database itself refuses bad data, even if application code has a bug."""
import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Booking, Event, Seat, User, Venue
from app.models.enums import BookingStatus
from datetime import datetime, timezone


def _seed_seat(db):
    user = User(email="u@test.com", password_hash="x")
    venue = Venue(name="Main Hall", city="Bengaluru", capacity=100)
    db.add_all([user, venue])
    db.flush()
    event = Event(venue_id=venue.id, name="Fest Night", category="music", base_price=50000,
                  starts_at=datetime(2027, 1, 20, 18, 0, tzinfo=timezone.utc))
    db.add(event)
    db.flush()
    seat = Seat(event_id=event.id, label="A1", price=50000)
    db.add(seat)
    db.commit()
    return user, seat


def test_second_active_booking_for_same_seat_is_rejected(db_session):
    user, seat = _seed_seat(db_session)
    db_session.add(Booking(user_id=user.id, seat_id=seat.id))
    db_session.commit()

    db_session.add(Booking(user_id=user.id, seat_id=seat.id))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_seat_can_be_rebooked_after_cancellation(db_session):
    user, seat = _seed_seat(db_session)
    first = Booking(user_id=user.id, seat_id=seat.id)
    db_session.add(first)
    db_session.commit()

    first.status = BookingStatus.CANCELLED
    db_session.commit()

    db_session.add(Booking(user_id=user.id, seat_id=seat.id))
    db_session.commit()   # allowed: the old booking is no longer active


def test_duplicate_seat_label_in_same_event_is_rejected(db_session):
    _, seat = _seed_seat(db_session)
    db_session.add(Seat(event_id=seat.event_id, label="A1", price=1))
    with pytest.raises(IntegrityError):
        db_session.commit()
