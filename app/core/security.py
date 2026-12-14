"""Password hashing and JWT creation/verification. No database access here."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, email: str, role: str, *,
                        secret: str | None = None,
                        expires_minutes: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    minutes = settings.jwt_expiration_minutes if expires_minutes is None else expires_minutes
    payload = {
        "sub": email,
        "uid": user_id,
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, secret or settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, *, secret: str | None = None) -> dict:
    """Verifies signature and expiry. Raises jwt.PyJWTError if anything is wrong."""
    return jwt.decode(token, secret or settings.jwt_secret, algorithms=[settings.jwt_algorithm])
