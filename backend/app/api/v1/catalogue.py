"""BE-API-06 departments, BE-API-07 items, BE-API-08 suppliers."""
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AdminOnly, AnyRole
from app.core.pagination import PageParams, paginate_by_name
from app.models.catalogue import Department, Item, Supplier
from app.models.user import User
from app.schemas.catalogue import (
    Category,
    DepartmentIn,
    DepartmentOut,
    DepartmentPatch,
    ItemIn,
    ItemOut,
    ItemPatch,
    SupplierIn,
    SupplierOut,
    SupplierPatch,
)
from app.services.catalogue import create_row, update_row

router = APIRouter()


def _page(rows_page: dict, schema) -> dict:
    return {"data": [schema.model_validate(r) for r in rows_page["rows"]],
            "next_cursor": rows_page["next_cursor"]}


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _register(prefix: str, model, in_schema, patch_schema, out_schema, tag: str,
              list_endpoint):
    router.add_api_route(f"/{prefix}", list_endpoint, methods=["GET"], tags=[tag],
                         summary=f"List {prefix}")

    async def create(body: in_schema, user: User = AdminOnly, db: AsyncSession = Depends(get_db)):
        return out_schema.model_validate(
            await create_row(db, model, user.facility_id, body.model_dump()))

    async def update(row_id: uuid.UUID, body: patch_schema, user: User = AdminOnly,
               db: AsyncSession = Depends(get_db)):
        return out_schema.model_validate(
            await update_row(db, model, user.facility_id, row_id, body, out_schema))

    router.add_api_route(f"/{prefix}", create, methods=["POST"], status_code=201,
                         response_model=out_schema, tags=[tag], summary=f"Create {tag}")
    router.add_api_route(f"/{prefix}/{{row_id}}", update, methods=["PATCH"],
                         response_model=out_schema, tags=[tag], summary=f"Update {tag}")


async def list_departments(page: PageParams = Depends(), user: User = AnyRole,
                     db: AsyncSession = Depends(get_db)):
    stmt = select(Department).where(Department.facility_id == user.facility_id)
    return _page(await paginate_by_name(db, stmt, Department, page), DepartmentOut)


async def list_suppliers(page: PageParams = Depends(), user: User = AnyRole,
                   db: AsyncSession = Depends(get_db)):
    stmt = select(Supplier).where(Supplier.facility_id == user.facility_id)
    return _page(await paginate_by_name(db, stmt, Supplier, page), SupplierOut)


async def list_items(search: str | None = Query(None, max_length=200),
               category: Category | None = None,
               page: PageParams = Depends(), user: User = AnyRole,
               db: AsyncSession = Depends(get_db)):
    stmt = select(Item).where(Item.facility_id == user.facility_id)
    if search:
        stmt = stmt.where(Item.name.ilike(f"%{_escape_like(search)}%", escape="\\"))
    if category:
        stmt = stmt.where(Item.category == category)
    return _page(await paginate_by_name(db, stmt, Item, page), ItemOut)


_register("departments", Department, DepartmentIn, DepartmentPatch, DepartmentOut,
          "department", list_departments)
_register("items", Item, ItemIn, ItemPatch, ItemOut, "item", list_items)
_register("suppliers", Supplier, SupplierIn, SupplierPatch, SupplierOut, "supplier",
          list_suppliers)
