from datetime import datetime, timezone

from sqlalchemy import (CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer,
                        String, Text, UniqueConstraint, func, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK
from app.models.enums import BookingStatus, PaymentStatus, Role, SeatStatus


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _enum(e):
    # Stored as VARCHAR (not a native PG enum) so adding a value later is a simple migration
    return Enum(e, native_enum=False, length=20, create_constraint=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(_enum(Role), nullable=False, default=Role.USER,
                                       server_default="USER")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=_now, server_default=func.now())
    __table_args__ = (CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),)


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    address: Mapped[str | None] = mapped_column(String(500))
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_venues_capacity"),
        Index("idx_venues_city", "city"),
    )


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    base_price: Mapped[int] = mapped_column(Integer, nullable=False)  # paise: never store money as float
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=_now, server_default=func.now())
    venue: Mapped[Venue] = relationship()

    __table_args__ = (
        CheckConstraint("base_price >= 0", name="ck_events_base_price"),
        Index("idx_events_category_starts", "category", "starts_at"),
        Index("idx_events_venue", "venue_id"),
    )


class Seat(Base):
    __tablename__ = "seats"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), nullable=False)
    label: Mapped[str] = mapped_column(String(20), nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[SeatStatus] = mapped_column(_enum(SeatStatus), nullable=False,
                                               default=SeatStatus.AVAILABLE,
                                               server_default="AVAILABLE")
    event: Mapped[Event] = relationship()   # Python-side link only: no schema change
    __table_args__ = (
        UniqueConstraint("event_id", "label", name="uq_seats_event_label"),
        CheckConstraint("price >= 0", name="ck_seats_price"),
        CheckConstraint("status IN ('AVAILABLE', 'HELD', 'SOLD')", name="ck_seats_status"),
        # hottest query: "available seats for this event"
        Index("idx_seats_event_status", "event_id", "status"),
    )


_ACTIVE = "status IN ('PENDING', 'PAID', 'CONFIRMED')"


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    seat_id: Mapped[int] = mapped_column(ForeignKey("seats.id"), nullable=False)
    status: Mapped[BookingStatus] = mapped_column(_enum(BookingStatus), nullable=False,
                                                  default=BookingStatus.PENDING,
                                                  server_default="PENDING")
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=_now, server_default=func.now())
    seat: Mapped[Seat] = relationship()     # Python-side link only: no schema change
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'PAID', 'CONFIRMED', 'CANCELLED')",
                        name="ck_bookings_status"),
        # Safety net: at most ONE active booking per seat, enforced by the database itself.
        Index("uq_active_booking_per_seat", "seat_id", unique=True,
              postgresql_where=text(_ACTIVE), sqlite_where=text(_ACTIVE)),
        Index("idx_bookings_user", "user_id"),
    )


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(_enum(PaymentStatus), nullable=False,
                                                  default=PaymentStatus.PENDING,
                                                  server_default="PENDING")
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                 default=_now, server_default=func.now())
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_payments_amount"),
        CheckConstraint("status IN ('PENDING', 'SUCCESS', 'FAILED')", name="ck_payments_status"),
        Index("idx_payments_booking", "booking_id"),
    )
