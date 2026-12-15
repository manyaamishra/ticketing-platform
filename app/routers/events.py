from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import require_role
from app.db.session import get_db
from app.models.enums import Role, SeatStatus
from app.schemas.catalog import (EventCreate, EventDetail, EventOut, EventUpdate, SeatOut,
                                 SeatsCreate, SeatsCreated)
from app.schemas.common import Page, PageParams, page_params
from app.services import catalog_service

router = APIRouter(prefix="/events", tags=["events"])
admin_only = [Depends(require_role(Role.ADMIN))]

SortKey = Literal["starts_at", "-starts_at", "price", "-price", "name"]


@router.post("", response_model=EventOut, status_code=status.HTTP_201_CREATED,
             dependencies=admin_only)
def create_event(req: EventCreate, db: Session = Depends(get_db)):
    return catalog_service.create_event(db, req)


@router.get("", response_model=Page[EventOut])
def search_events(
    city: str | None = Query(None, max_length=100, examples=["Bengaluru"]),
    category: str | None = Query(None, max_length=50, examples=["music"]),
    q: str | None = Query(None, max_length=100, description="Text to find in the event name"),
    date_from: date | None = Query(None, description="UTC date, inclusive. Default: now"),
    date_to: date | None = Query(None, description="UTC date, inclusive"),
    sort: SortKey = Query("starts_at", description="Prefix with - for descending"),
    params: PageParams = Depends(page_params),
    db: Session = Depends(get_db),
):
    """Public. Without date_from, only upcoming events are listed."""
    return catalog_service.search_events(db, city=city, category=category, q=q,
                                         date_from=date_from, date_to=date_to, sort=sort,
                                         params=params)


@router.get("/{event_id}", response_model=EventDetail)
def get_event(event_id: int, db: Session = Depends(get_db)):
    return catalog_service.get_event(db, event_id)


@router.patch("/{event_id}", response_model=EventOut, dependencies=admin_only)
def update_event(event_id: int, req: EventUpdate, db: Session = Depends(get_db)):
    return catalog_service.update_event(db, event_id, req)


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=admin_only)
def delete_event(event_id: int, db: Session = Depends(get_db)):
    catalog_service.delete_event(db, event_id)


@router.post("/{event_id}/seats", response_model=SeatsCreated,
             status_code=status.HTTP_201_CREATED, dependencies=admin_only)
def add_seats(event_id: int, req: SeatsCreate, db: Session = Depends(get_db)):
    return catalog_service.add_seats(db, event_id, req)


@router.get("/{event_id}/seats", response_model=list[SeatOut])
def list_seats(event_id: int, status: SeatStatus | None = None,
               db: Session = Depends(get_db)):
    """Public seat map. Not paginated: a client draws the whole map at once."""
    return catalog_service.list_seats(db, event_id, status)
