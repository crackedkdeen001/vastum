"""Auth dependencies and the BE-AUTH permission matrix."""
import uuid
from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import decode_token
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)


async def load_active_user(db: AsyncSession, user_id: str) -> User:
    try:
        uid = uuid.UUID(user_id)
    except ValueError as exc:
        raise AppError("UNAUTHORISED", "Invalid token", status=401) from exc
    user = await db.get(User, uid)
    if user is None or not user.is_active:
        raise AppError("UNAUTHORISED", "User is not active", status=401)
    return user


async def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    if creds is None or creds.scheme.lower() != "bearer":
        raise AppError("UNAUTHORISED", "Missing bearer token", status=401)
    claims = decode_token(creds.credentials, "access")
    return await load_active_user(db, claims["sub"])


def require_role(*roles: str) -> Callable[..., User]:
    async def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise AppError("FORBIDDEN", "Your role cannot perform this action", status=403)
        return user
    return checker


AdminOnly = Depends(require_role("admin"))
AnyRole = Depends(current_user)
