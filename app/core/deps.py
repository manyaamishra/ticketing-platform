from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from app.core.errors import ApiException
from app.core.security import decode_access_token
from app.models.enums import Role

# tokenUrl makes the "Authorize" button work in Swagger (/docs)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: int
    email: str
    role: Role


def get_current_user(token: str | None = Depends(oauth2_scheme)) -> CurrentUser:
    """Stateless: everything we need is inside the signed token, so no DB call per request."""
    if not token:
        raise ApiException(401, "UNAUTHORIZED", "Authentication required")
    try:
        claims = decode_access_token(token)
        return CurrentUser(id=int(claims["uid"]), email=claims["sub"], role=Role(claims["role"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise ApiException(401, "UNAUTHORIZED", "Invalid or expired token")


def require_role(*roles: Role):
    def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in roles:
            raise ApiException(403, "FORBIDDEN", "You do not have permission")
        return user
    return checker
