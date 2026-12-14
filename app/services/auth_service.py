from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiException
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User
from app.models.enums import Role
from app.repositories import user_repo
from app.schemas.auth import RegisterRequest, TokenResponse


def _normalize(email: str) -> str:
    return email.strip().lower()


def _token_for(user: User) -> TokenResponse:
    token = create_access_token(user.id, user.email, user.role.value)
    return TokenResponse(access_token=token, role=user.role.value,
                         expires_in=settings.jwt_expiration_minutes * 60)


def register(db: Session, req: RegisterRequest) -> TokenResponse:
    email = _normalize(req.email)
    if user_repo.get_by_email(db, email):
        raise ApiException(409, "EMAIL_TAKEN", "Email is already registered")
    user = user_repo.create(db, User(
        email=email,
        password_hash=hash_password(req.password),
        role=Role.USER,   # public signup can NEVER create an admin
    ))
    return _token_for(user)


def login(db: Session, email: str, password: str) -> TokenResponse:
    # Same error for "no such user" and "wrong password": don't reveal which emails exist
    user = user_repo.get_by_email(db, _normalize(email))
    if user is None or not verify_password(password, user.password_hash):
        raise ApiException(401, "INVALID_CREDENTIALS", "Invalid email or password")
    return _token_for(user)
