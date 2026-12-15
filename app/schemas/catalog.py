"""Venues, events and seats: what admins send in and what everyone gets back."""
import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import SeatStatus
from app.schemas.common import to_utc


_STRIP = ConfigDict(str_strip_whitespace=True)   # "  Mumbai " -> "Mumbai" before length checks


# ---------- venues ----------
class VenueCreate(BaseModel):
    model_config = _STRIP
    name: str = Field(min_length=1, max_length=255)
    city: str = Field(min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    capacity: int = Field(gt=0, le=200_000)


class VenueUpdate(BaseModel):
    """PATCH: send only the fields you want to change."""
    model_config = _STRIP
    name: str | None = Field(default=None, min_length=1, max_length=255)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    capacity: int | None = Field(default=None, gt=0, le=200_000)


class VenueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    city: str
    address: str | None
    capacity: int


# ---------- events ----------
class EventCreate(BaseModel):
    model_config = _STRIP
    venue_id: int
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    category: str = Field(min_length=1, max_length=50, examples=["music"])
    starts_at: datetime = Field(examples=["2027-01-20T18:30:00+05:30"])
    base_price: int = Field(ge=0, description="In paise: 50000 = Rs 500.00")

    @field_validator("category")
    @classmethod
    def _category(cls, v: str) -> str:
        return v.strip().lower()   # "Music" and "music" are the same category

    @field_validator("starts_at")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        return to_utc(v)


class EventUpdate(BaseModel):
    """PATCH: send only the fields you want to change. Moving an event to another venue is
    not allowed (its seats belong to the old venue's layout)."""
    model_config = _STRIP
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    starts_at: datetime | None = None
    base_price: int | None = Field(default=None, ge=0)

    @field_validator("category")
    @classmethod
    def _category(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else v

    @field_validator("starts_at")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return to_utc(v)


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str | None
    category: str
    starts_at: datetime
    base_price: int
    venue: VenueOut

    @field_validator("starts_at")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        return to_utc(v)


class EventDetail(EventOut):
    seats_total: int
    seats_available: int


# ---------- seats ----------
_ROW = re.compile(r"^[A-Z]{1,3}$")


class SeatsCreate(BaseModel):
    """Generates a grid: rows ["A","B"] x seats_per_row 3 -> A1 A2 A3 B1 B2 B3."""
    rows: list[str] = Field(min_length=1, max_length=100, examples=[["A", "B", "C"]])
    seats_per_row: int = Field(gt=0, le=500, examples=[10])
    price: int | None = Field(default=None, ge=0,
                              description="In paise. Leave empty to use the event's base_price")

    @field_validator("rows")
    @classmethod
    def _rows(cls, v: list[str]) -> list[str]:
        rows = [r.strip().upper() for r in v]
        if any(not _ROW.match(r) for r in rows):
            raise ValueError("each row must be 1-3 letters, e.g. 'A' or 'AA'")
        if len(set(rows)) != len(rows):
            raise ValueError("rows must not repeat")
        return rows


class SeatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    label: str
    price: int
    status: SeatStatus


class SeatsCreated(BaseModel):
    created: int
    seats_total: int
