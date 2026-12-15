from datetime import datetime

from pydantic import BaseModel, field_validator

from app.models import Booking
from app.models.enums import BookingStatus
from app.schemas.common import to_utc


class BookingCreate(BaseModel):
    seat_id: int


class BookingOut(BaseModel):
    id: int
    status: BookingStatus
    seat_id: int
    seat_label: str
    price: int
    event_id: int
    event_name: str
    event_starts_at: datetime
    expires_at: datetime | None
    created_at: datetime

    @field_validator("event_starts_at", "expires_at", "created_at")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return to_utc(v)

    @classmethod
    def from_booking(cls, b: Booking) -> "BookingOut":
        # Flattened on purpose: the client gets everything for a "My tickets" screen in one call
        return cls(id=b.id, status=b.status, seat_id=b.seat_id, seat_label=b.seat.label,
                   price=b.seat.price, event_id=b.seat.event_id, event_name=b.seat.event.name,
                   event_starts_at=b.seat.event.starts_at, expires_at=b.expires_at,
                   created_at=b.created_at)
