"""Test data builders. Rows are created straight through the ORM (no HTTP)."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.models.facility import Facility
from app.models.user import User

DEFAULT_PASSWORD = "correct-horse-1"


async def make_facility(db: AsyncSession, name: str = "Test Hospital") -> Facility:
    facility = Facility(name=name)
    db.add(facility)
    await db.flush()
    return facility


async def make_user(db: AsyncSession, facility: Facility, role: str = "admin", *,
              email: str | None = None, password: str = DEFAULT_PASSWORD,
              is_active: bool = True) -> User:
    user = User(
        facility_id=facility.id,
        full_name=f"{role.title()} User",
        email=email or f"{role}-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
    )
    db.add(user)
    await db.flush()
    return user


def headers_for(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user)}"}
