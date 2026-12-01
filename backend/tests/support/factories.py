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
              is_active: bool = True, full_name: str | None = None) -> User:
    user = User(
        facility_id=facility.id,
        full_name=full_name or f"{role.title()} User",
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


async def make_department(db: AsyncSession, facility: Facility, name: str = "Emergency", *,
                          is_active: bool = True):
    from app.models.catalogue import Department
    dept = Department(facility_id=facility.id, name=name, is_active=is_active)
    db.add(dept)
    await db.flush()
    return dept


async def make_item(db: AsyncSession, facility: Facility, name: str = "Ceftriaxone 1 g", *,
                    category: str = "drug", base_unit: str = "vial", is_active: bool = True,
                    reorder_level: int | None = None, **fields):
    from app.models.catalogue import Item
    item = Item(facility_id=facility.id, name=name, category=category, base_unit=base_unit,
                is_active=is_active, reorder_level=reorder_level, **fields)
    db.add(item)
    await db.flush()
    return item


async def make_supplier(db: AsyncSession, facility: Facility, name: str = "MedSupply Ltd"):
    from app.models.catalogue import Supplier
    supplier = Supplier(facility_id=facility.id, name=name)
    db.add(supplier)
    await db.flush()
    return supplier
