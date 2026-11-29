"""Shared create/update logic for departments, items and suppliers (BE-API-06..08)."""
import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError


def duplicate_name_error() -> AppError:
    return AppError("VALIDATION_ERROR", "A record with this name already exists",
                    status=409, details={"field": "name"})


async def get_owned(db: AsyncSession, model, facility_id: uuid.UUID, row_id: uuid.UUID):
    """Tenancy (BE-0): another facility's row is indistinguishable from a missing one."""
    row = await db.scalar(select(model).where(model.id == row_id, model.facility_id == facility_id))
    if row is None:
        raise AppError("NOT_FOUND", f"{model.__name__} not found", status=404)
    return row


async def create_row(db: AsyncSession, model, facility_id: uuid.UUID, data: dict[str, Any]):
    row = model(facility_id=facility_id, **data)
    try:
        async with db.begin_nested():
            db.add(row)
            await db.flush()
    except IntegrityError as exc:
        raise duplicate_name_error() from exc
    await db.commit()
    await db.refresh(row)
    return row


async def update_row(db: AsyncSession, model, facility_id: uuid.UUID, row_id: uuid.UUID,
               patch: BaseModel, out_schema: type[BaseModel]):
    row = await get_owned(db, model, facility_id, row_id)
    changes = patch.model_dump(exclude_unset=True)
    client_version = changes.pop("version", None)
    if client_version is not None and client_version != row.version:
        # BE-SYNC-04: reject the write and hand back the server copy.
        raise AppError("STALE_VERSION", "This record was changed on the server", status=409,
                       details={"current": out_schema.model_validate(row).model_dump(mode="json")})
    for field, value in changes.items():
        column = model.__table__.columns[field]
        if value is None and not column.nullable:
            raise AppError("VALIDATION_ERROR", f"{field} cannot be null", status=422,
                           details={"field": field})
        setattr(row, field, value)
    row.version += 1
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError as exc:
        raise duplicate_name_error() from exc
    await db.commit()
    await db.refresh(row)
    return row
