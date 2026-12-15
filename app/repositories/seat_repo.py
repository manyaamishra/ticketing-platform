from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Seat
from app.models.enums import SeatStatus


def get(db: Session, seat_id: int) -> Seat | None:
    return db.scalar(select(Seat).options(joinedload(Seat.event)).where(Seat.id == seat_id))


def list_for_event(db: Session, event_id: int, status: SeatStatus | None) -> list[Seat]:
    stmt = select(Seat).where(Seat.event_id == event_id)
    if status:
        stmt = stmt.where(Seat.status == status)   # served by idx_seats_event_status
    # order A1, A2, ..., A10 (not A1, A10, A2): by label length, then label
    return list(db.scalars(stmt.order_by(func.length(Seat.label), Seat.label)).all())


def count_for_event(db: Session, event_id: int) -> int:
    return db.scalar(select(func.count(Seat.id)).where(Seat.event_id == event_id))


def existing_labels(db: Session, event_id: int, labels: list[str]) -> set[str]:
    rows = db.scalars(select(Seat.label).where(Seat.event_id == event_id,
                                               Seat.label.in_(labels)))
    return set(rows)


def delete_for_event(db: Session, event_id: int) -> None:
    db.execute(delete(Seat).where(Seat.event_id == event_id))
