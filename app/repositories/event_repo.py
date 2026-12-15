from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Booking, Event, Seat, Venue
from app.models.enums import SeatStatus
from app.schemas.common import PageParams


@dataclass(frozen=True)
class EventFilters:
    city: str | None = None
    category: str | None = None
    q: str | None = None
    starts_from: datetime | None = None   # inclusive
    starts_before: datetime | None = None  # exclusive


# Whitelist: the client picks a key, never a raw column name (no SQL injection via ?sort=)
SORTS = {
    "starts_at": (Event.starts_at.asc(),),
    "-starts_at": (Event.starts_at.desc(),),
    "price": (Event.base_price.asc(),),
    "-price": (Event.base_price.desc(),),
    "name": (Event.name.asc(),),
}


def get(db: Session, event_id: int) -> Event | None:
    return db.scalar(select(Event).options(joinedload(Event.venue)).where(Event.id == event_id))


def search(db: Session, f: EventFilters, sort: str, params: PageParams) -> tuple[list[Event], int]:
    stmt = select(Event).join(Event.venue)
    if f.city:
        stmt = stmt.where(func.lower(Venue.city) == f.city.strip().lower())
    if f.category:
        stmt = stmt.where(Event.category == f.category.strip().lower())
    if f.q:
        # escape LIKE wildcards so a search for "50%" means the text "50%"
        term = f.q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Event.name.ilike(f"%{term}%", escape="\\"))
    if f.starts_from:
        stmt = stmt.where(Event.starts_at >= f.starts_from)
    if f.starts_before:
        stmt = stmt.where(Event.starts_at < f.starts_before)

    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    # Event.id as a tie-breaker keeps pages stable when two events share a start time
    stmt = (stmt.options(joinedload(Event.venue))
            .order_by(*SORTS[sort], Event.id)
            .offset(params.offset).limit(params.size))
    return list(db.scalars(stmt).all()), total


def seat_counts(db: Session, event_id: int) -> tuple[int, int]:
    """(total seats, available seats) in one query."""
    row = db.execute(
        select(func.count(Seat.id),
               func.count(Seat.id).filter(Seat.status == SeatStatus.AVAILABLE))
        .where(Seat.event_id == event_id)
    ).one()
    return row[0], row[1]


def has_bookings(db: Session, event_id: int) -> bool:
    return db.scalar(select(exists().where(Booking.seat_id == Seat.id,
                                           Seat.event_id == event_id)))
