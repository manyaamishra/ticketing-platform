from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import require_role
from app.db.session import get_db
from app.models.enums import Role
from app.schemas.catalog import VenueCreate, VenueOut, VenueUpdate
from app.schemas.common import Page, PageParams, page_params
from app.services import catalog_service

router = APIRouter(prefix="/venues", tags=["venues"])
admin_only = [Depends(require_role(Role.ADMIN))]


@router.post("", response_model=VenueOut, status_code=status.HTTP_201_CREATED,
             dependencies=admin_only)
def create_venue(req: VenueCreate, db: Session = Depends(get_db)):
    return catalog_service.create_venue(db, req)


@router.get("", response_model=Page[VenueOut])
def list_venues(city: str | None = Query(None, max_length=100),
                params: PageParams = Depends(page_params), db: Session = Depends(get_db)):
    return catalog_service.list_venues(db, city, params)


@router.get("/{venue_id}", response_model=VenueOut)
def get_venue(venue_id: int, db: Session = Depends(get_db)):
    return catalog_service.get_venue(db, venue_id)


@router.patch("/{venue_id}", response_model=VenueOut, dependencies=admin_only)
def update_venue(venue_id: int, req: VenueUpdate, db: Session = Depends(get_db)):
    return catalog_service.update_venue(db, venue_id, req)


@router.delete("/{venue_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=admin_only)
def delete_venue(venue_id: int, db: Session = Depends(get_db)):
    catalog_service.delete_venue(db, venue_id)
