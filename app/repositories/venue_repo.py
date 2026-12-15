from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models import Event, Seat, Venue
from app.schemas.common import PageParams


def get(db: Session, venue_id: int) -> Venue | None:
    return db.get(Venue, venue_id)


def search(db: Session, city: str | None, params: PageParams) -> tuple[list[Venue], int]:
    stmt = select(Venue)
    if city:
        stmt = stmt.where(func.lower(Venue.city) == city.strip().lower())
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Venue.name, Venue.id)
                       .offset(params.offset).limit(params.size)).all()
    return list(items), total


def has_events(db: Session, venue_id: int) -> bool:
    return db.scalar(select(exists().where(Event.venue_id == venue_id)))


def largest_event_seat_count(db: Session, venue_id: int) -> int:
    """Seats in this venue's biggest event: capacity must never drop below it."""
    per_event = (select(func.count(Seat.id).label("n"))
                 .join(Event, Seat.event_id == Event.id)
                 .where(Event.venue_id == venue_id)
                 .group_by(Seat.event_id).subquery())
    return db.scalar(select(func.coalesce(func.max(per_event.c.n), 0)))
