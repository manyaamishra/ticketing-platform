"""Booking a seat, listing and cancelling bookings.

Day 2 safety model:
  1. Check the seat is AVAILABLE in application code (gives a clear error message).
  2. The partial unique index `uq_active_booking_per_seat` is the real guarantee: if two
     requests pass step 1 at the same moment, the database rejects the second INSERT and we
     turn that into a 409. So Day 2 can never double-book, but under heavy load the loser
     only finds out at commit time. Day 3 adds SELECT ... FOR UPDATE so requests queue up
     in order, and Redis seat holds.
"""
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentUser
from app.core.errors import ApiException
from app.models import Booking, Seat
from app.models.enums import BookingStatus, Role, SeatStatus
from app.repositories import booking_repo, seat_repo
from app.schemas.booking import BookingOut
from app.schemas.common import Page, PageParams, to_utc, utcnow


def release_expired_holds(db: Session, *, event_id: int | None = None,
                          user_id: int | None = None, seat_id: int | None = None) -> int:
    """Cancel PENDING bookings whose hold time has passed and free their seats.

    Day 2 does this lazily: whenever someone looks at seats or bookings. Day 3 moves holds to
    Redis keys with a TTL, and Day 4 adds a background job, so nothing waits for a reader.
    """
    stmt = select(Booking.id, Booking.seat_id).where(
        Booking.status == BookingStatus.PENDING, Booking.expires_at <= utcnow())
    if event_id is not None:
        stmt = stmt.join(Seat, Booking.seat_id == Seat.id).where(Seat.event_id == event_id)
    if user_id is not None:
        stmt = stmt.where(Booking.user_id == user_id)
    if seat_id is not None:
        stmt = stmt.where(Booking.seat_id == seat_id)
    rows = db.execute(stmt).all()
    if not rows:
        return 0
    booking_ids = [r.id for r in rows]
    seat_ids = [r.seat_id for r in rows]
    db.execute(update(Booking).where(Booking.id.in_(booking_ids),
                                     Booking.status == BookingStatus.PENDING)
               .values(status=BookingStatus.CANCELLED))
    db.execute(update(Seat).where(Seat.id.in_(seat_ids), Seat.status == SeatStatus.HELD)
               .values(status=SeatStatus.AVAILABLE))
    db.commit()
    db.expire_all()   # objects already loaded in this session must re-read the new statuses
    return len(rows)


def _replay(existing: Booking, user: CurrentUser, seat_id: int) -> BookingOut:
    """Same Idempotency-Key again: return the original booking instead of making a new one."""
    if existing.user_id != user.id or existing.seat_id != seat_id:
        raise ApiException(409, "IDEMPOTENCY_KEY_REUSED",
                           "This Idempotency-Key was already used for a different request")
    return BookingOut.from_booking(existing)


def create_booking(db: Session, user: CurrentUser, seat_id: int,
                   idempotency_key: str | None) -> tuple[BookingOut, bool]:
    """Returns (booking, created). created=False means an idempotent replay."""
    if idempotency_key:
        existing = booking_repo.get_by_idempotency_key(db, idempotency_key)
        if existing:
            return _replay(existing, user, seat_id), False

    release_expired_holds(db, seat_id=seat_id)
    seat = seat_repo.get(db, seat_id)
    if seat is None:
        raise ApiException(404, "SEAT_NOT_FOUND", f"Seat {seat_id} not found")
    if to_utc(seat.event.starts_at) <= utcnow():
        raise ApiException(409, "EVENT_ALREADY_STARTED", "This event has already started")
    if seat.status != SeatStatus.AVAILABLE:
        raise ApiException(409, "SEAT_UNAVAILABLE", f"Seat {seat.label} is not available")

    booking = Booking(user_id=user.id, seat_id=seat.id, status=BookingStatus.PENDING,
                      idempotency_key=idempotency_key,
                      expires_at=utcnow() + timedelta(minutes=settings.booking_hold_minutes))
    seat.status = SeatStatus.HELD
    db.add(booking)
    try:
        db.commit()   # booking + seat status change succeed or fail together
    except IntegrityError:
        db.rollback()
        # Lost a race. Either the same Idempotency-Key was sent twice at once...
        if idempotency_key:
            existing = booking_repo.get_by_idempotency_key(db, idempotency_key)
            if existing:
                return _replay(existing, user, seat_id), False
        # ...or someone else's booking for this seat committed first (unique index said no).
        raise ApiException(409, "SEAT_UNAVAILABLE", "Seat was just taken by another user")
    return BookingOut.from_booking(booking_repo.get(db, booking.id)), True


def list_my_bookings(db: Session, user: CurrentUser, status: BookingStatus | None,
                     params: PageParams) -> Page[BookingOut]:
    release_expired_holds(db, user_id=user.id)
    items, total = booking_repo.list_for_user(db, user.id, status, params)
    return Page[BookingOut].build([BookingOut.from_booking(b) for b in items], total, params)


def _visible_booking(db: Session, user: CurrentUser, booking_id: int) -> Booking:
    booking = booking_repo.get(db, booking_id)
    # 404 (not 403) for other people's bookings: don't confirm that the id exists
    if booking is None or (booking.user_id != user.id and user.role != Role.ADMIN):
        raise ApiException(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} not found")
    return booking


def get_booking(db: Session, user: CurrentUser, booking_id: int) -> BookingOut:
    booking = _visible_booking(db, user, booking_id)
    if release_expired_holds(db, seat_id=booking.seat_id):
        booking = booking_repo.get(db, booking_id)
    return BookingOut.from_booking(booking)


def cancel_booking(db: Session, user: CurrentUser, booking_id: int) -> BookingOut:
    booking = _visible_booking(db, user, booking_id)
    if booking.status == BookingStatus.CANCELLED:
        return BookingOut.from_booking(booking)   # cancelling twice is harmless
    if booking.status != BookingStatus.PENDING:
        # PAID/CONFIRMED would need a refund; payments arrive on a later day
        raise ApiException(409, "BOOKING_NOT_CANCELLABLE",
                           f"A {booking.status.value} booking cannot be cancelled yet")
    booking.status = BookingStatus.CANCELLED
    if booking.seat.status == SeatStatus.HELD:
        booking.seat.status = SeatStatus.AVAILABLE
    db.commit()
    return BookingOut.from_booking(booking)
