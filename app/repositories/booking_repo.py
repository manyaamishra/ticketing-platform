from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Booking, Seat
from app.models.enums import BookingStatus
from app.schemas.common import PageParams

ACTIVE = (BookingStatus.PENDING, BookingStatus.PAID, BookingStatus.CONFIRMED)

# Load seat + event in the same query (avoids the "N+1 queries" problem on lists)
_WITH_SEAT = joinedload(Booking.seat).joinedload(Seat.event)


def get(db: Session, booking_id: int) -> Booking | None:
    return db.scalar(select(Booking).options(_WITH_SEAT).where(Booking.id == booking_id))


def get_by_idempotency_key(db: Session, key: str) -> Booking | None:
    return db.scalar(select(Booking).options(_WITH_SEAT).where(Booking.idempotency_key == key))


def active_for_seat(db: Session, seat_id: int) -> Booking | None:
    return db.scalar(select(Booking).where(Booking.seat_id == seat_id,
                                           Booking.status.in_(ACTIVE)))


def list_for_user(db: Session, user_id: int, status: BookingStatus | None,
                  params: PageParams) -> tuple[list[Booking], int]:
    stmt = select(Booking).where(Booking.user_id == user_id)
    if status:
        stmt = stmt.where(Booking.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.options(_WITH_SEAT)
                       .order_by(Booking.created_at.desc(), Booking.id.desc())
                       .offset(params.offset).limit(params.size)).all()
    return list(items), total
