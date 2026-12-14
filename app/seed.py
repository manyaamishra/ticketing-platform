import logging

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models import User
from app.models.enums import Role
from app.repositories import user_repo

log = logging.getLogger("app.seed")


def seed_admin(db: Session) -> None:
    """Create one admin if missing (public signup can only create normal users)."""
    email = settings.admin_email.strip().lower()
    if user_repo.get_by_email(db, email):
        return
    user_repo.create(db, User(email=email, password_hash=hash_password(settings.admin_password),
                              role=Role.ADMIN))
    log.info("Seeded admin user %s", email)
