from fastapi import APIRouter, Depends

from app.core.deps import CurrentUser, require_role
from app.models.enums import Role

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/ping")
def ping(user: CurrentUser = Depends(require_role(Role.ADMIN))):
    """ADMIN only. Replaced by real admin endpoints on Day 2."""
    return {"status": "admin ok", "admin": user.email}
