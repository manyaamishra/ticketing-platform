"""initial schema: users, venues, events, seats, bookings, payments

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
ACTIVE = sa.text("status IN ('PENDING', 'PAID', 'CONFIRMED')")


def _created_at():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                     server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", PK, primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False, server_default="USER"),
        _created_at(),
        sa.CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
    )

    op.create_table(
        "venues",
        sa.Column("id", PK, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("address", sa.String(500)),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.CheckConstraint("capacity > 0", name="ck_venues_capacity"),
    )
    op.create_index("idx_venues_city", "venues", ["city"])

    op.create_table(
        "events",
        sa.Column("id", PK, primary_key=True, autoincrement=True),
        sa.Column("venue_id", PK, sa.ForeignKey("venues.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("base_price", sa.Integer, nullable=False),
        _created_at(),
        sa.CheckConstraint("base_price >= 0", name="ck_events_base_price"),
    )
    op.create_index("idx_events_category_starts", "events", ["category", "starts_at"])
    op.create_index("idx_events_venue", "events", ["venue_id"])

    op.create_table(
        "seats",
        sa.Column("id", PK, primary_key=True, autoincrement=True),
        sa.Column("event_id", PK, sa.ForeignKey("events.id"), nullable=False),
        sa.Column("label", sa.String(20), nullable=False),
        sa.Column("price", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="AVAILABLE"),
        sa.UniqueConstraint("event_id", "label", name="uq_seats_event_label"),
        sa.CheckConstraint("price >= 0", name="ck_seats_price"),
        sa.CheckConstraint("status IN ('AVAILABLE', 'HELD', 'SOLD')", name="ck_seats_status"),
    )
    op.create_index("idx_seats_event_status", "seats", ["event_id", "status"])

    op.create_table(
        "bookings",
        sa.Column("id", PK, primary_key=True, autoincrement=True),
        sa.Column("user_id", PK, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("seat_id", PK, sa.ForeignKey("seats.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("idempotency_key", sa.String(100), unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        _created_at(),
        sa.CheckConstraint("status IN ('PENDING', 'PAID', 'CONFIRMED', 'CANCELLED')",
                           name="ck_bookings_status"),
    )
    # Safety net: at most ONE active booking per seat, enforced by the database itself
    op.create_index("uq_active_booking_per_seat", "bookings", ["seat_id"], unique=True,
                    postgresql_where=ACTIVE, sqlite_where=ACTIVE)
    op.create_index("idx_bookings_user", "bookings", ["user_id"])

    op.create_table(
        "payments",
        sa.Column("id", PK, primary_key=True, autoincrement=True),
        sa.Column("booking_id", PK, sa.ForeignKey("bookings.id"), nullable=False),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("idempotency_key", sa.String(100), nullable=False, unique=True),
        _created_at(),
        sa.CheckConstraint("amount >= 0", name="ck_payments_amount"),
        sa.CheckConstraint("status IN ('PENDING', 'SUCCESS', 'FAILED')", name="ck_payments_status"),
    )
    op.create_index("idx_payments_booking", "payments", ["booking_id"])


def downgrade() -> None:
    op.drop_table("payments")
    op.drop_table("bookings")
    op.drop_table("seats")
    op.drop_table("events")
    op.drop_table("venues")
    op.drop_table("users")
