from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_current_user
from app.db.session import get_db
from app.models.enums import BookingStatus
from app.schemas.booking import BookingCreate, BookingOut
from app.schemas.common import Page, PageParams, page_params
from app.services import booking_service

router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(
    req: BookingCreate,
    response: Response,
    idempotency_key: str | None = Header(
        None, alias="Idempotency-Key", min_length=8, max_length=100,
        description="Optional. Send the same value when retrying, so a retry never books twice"),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Holds the seat for BOOKING_HOLD_MINUTES (status PENDING). Payment comes on a later day."""
    booking, created = booking_service.create_booking(db, user, req.seat_id, idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK   # replay of an earlier request
    return booking


@router.get("/me", response_model=Page[BookingOut])
def my_bookings(status: BookingStatus | None = None,
                params: PageParams = Depends(page_params),
                user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return booking_service.list_my_bookings(db, user, status, params)


@router.get("/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, user: CurrentUser = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """Owner or ADMIN."""
    return booking_service.get_booking(db, user, booking_id)


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: int, user: CurrentUser = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """Owner or ADMIN. Only PENDING bookings can be cancelled for now."""
    return booking_service.cancel_booking(db, user, booking_id)
