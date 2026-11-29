"""BE-0 cursor pagination: ?limit=50&cursor=<opaque>, response has next_cursor or null.

The cursor is an opaque base64 of the last row's sort-key values. Keyset queries
compare (k1, k2, ..., id) as a row tuple, so every page is a single index range scan.
"""
import base64
import json
import uuid
from collections.abc import Callable, Sequence
from datetime import date, datetime
from typing import Any

from fastapi import Query
from sqlalchemy import Row, Select, func, literal, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import AppError

MAX_LIMIT = 200


class PageParams:
    def __init__(self, limit: int = Query(50, ge=1, le=MAX_LIMIT),
                 cursor: str | None = Query(None)):
        self.limit = limit
        self.cursor = cursor


def _to_json(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _invalid_cursor(exc: Exception | None = None) -> AppError:
    return AppError("VALIDATION_ERROR", "Invalid cursor", status=422,
                    details={"field": "cursor"})


def encode_cursor(values: Sequence[Any]) -> str:
    raw = json.dumps([_to_json(v) for v in values]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str, decoders: Sequence[Callable[[Any], Any]]) -> list[Any]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        values = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if not isinstance(values, list) or len(values) != len(decoders):
            raise ValueError("cursor shape")
        return [decode(v) for decode, v in zip(decoders, values, strict=True)]
    except (ValueError, TypeError) as exc:
        raise _invalid_cursor(exc) from exc


async def keyset_page(
    db: AsyncSession,
    stmt: Select,
    keys: Sequence[ColumnElement],
    decoders: Sequence[Callable[[Any], Any]],
    page: PageParams,
    *,
    descending: bool = False,
) -> tuple[list[Row], str | None]:
    """Run `stmt` ordered by `keys` (all ascending or all descending; last key must be unique).

    Returns the page's rows (the sort keys are appended as extra columns) and the
    next cursor or None.
    """
    n_keys = len(keys)
    if page.cursor:
        values = decode_cursor(page.cursor, decoders)
        bound = tuple_(*[literal(v, k.type) for k, v in zip(keys, values, strict=True)])
        row_key = tuple_(*keys)
        stmt = stmt.where(row_key < bound if descending else row_key > bound)
    order = [k.desc() if descending else k.asc() for k in keys]
    stmt = stmt.add_columns(*keys).order_by(*order).limit(page.limit + 1)
    rows = list((await db.execute(stmt)).all())
    next_cursor = None
    if len(rows) > page.limit:
        rows = rows[: page.limit]
        next_cursor = encode_cursor(rows[-1][-n_keys:])
    return rows, next_cursor


async def paginate_by_name(db: AsyncSession, stmt: Select, model, page: PageParams) -> dict:
    """Keyset pagination of one entity ordered by (lower(name), id)."""
    rows, next_cursor = await keyset_page(
        db, stmt, [func.lower(model.name), model.id], [str, uuid.UUID], page)
    return {"rows": [row[0] for row in rows], "next_cursor": next_cursor}
