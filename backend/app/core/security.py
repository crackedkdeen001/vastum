"""BE-AUTH-01: argon2id password hashing, 15-min access and 30-day refresh JWTs."""
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from anyio import to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.errors import AppError

ACCESS_LIFETIME = timedelta(minutes=15)
REFRESH_LIFETIME = timedelta(days=30)
_ALGORITHM = "HS256"
_hasher = PasswordHasher()

TokenType = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# argon2 is deliberately slow (~tens of ms); run it in a worker thread so
# request handling on the event loop is not blocked.
async def hash_password_async(password: str) -> str:
    return await to_thread.run_sync(hash_password, password)


async def verify_password_async(password_hash: str, password: str) -> bool:
    return await to_thread.run_sync(verify_password, password_hash, password)


def generate_temporary_password() -> str:
    return secrets.token_urlsafe(12)


def _create_token(user, typ: TokenType, lifetime: timedelta) -> str:
    now = datetime.now(UTC).replace(microsecond=0)
    claims = {
        "sub": str(user.id),
        "fid": str(user.facility_id),
        "role": user.role,
        "typ": typ,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, get_settings().jwt_secret, algorithm=_ALGORITHM)


def create_access_token(user, lifetime: timedelta = ACCESS_LIFETIME) -> str:
    return _create_token(user, "access", lifetime)


def create_refresh_token(user, lifetime: timedelta = REFRESH_LIFETIME) -> str:
    return _create_token(user, "refresh", lifetime)


def decode_token(token: str, expected: TokenType) -> dict:
    try:
        claims = jwt.decode(token, get_settings().jwt_secret, algorithms=[_ALGORITHM],
                            options={"require": ["sub", "typ", "exp"]})
    except jwt.ExpiredSignatureError as exc:
        raise AppError("UNAUTHORISED", "Token has expired", status=401) from exc
    except jwt.PyJWTError as exc:
        raise AppError("UNAUTHORISED", "Invalid token", status=401) from exc
    if claims.get("typ") != expected:
        raise AppError("UNAUTHORISED", "Wrong token type", status=401)
    return claims
