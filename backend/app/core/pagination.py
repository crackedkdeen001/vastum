"""BE-0 cursor pagination. The cursor is an opaque base64 of the last row's sort key + id."""
import base64
import json
import uuid
from typing import Any

from fastapi import Query
from sqlalchemy import Select, func, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError

MAX_LIMIT = 200


class PageParams:
    def __init__(self, limit: int = Query(50, ge=1, le=MAX_LIMIT),
                 cursor: str | None = Query(None)):
        self.limit = limit
        self.cursor = cursor


def encode_cursor(key: Any, row_id: uuid.UUID) -> str:
    raw = json.dumps([key, str(row_id)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[Any, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        key, row_id = json.loads(base64.urlsafe_b64decode(padded.encode()))
        return key, uuid.UUID(row_id)
    except (ValueError, TypeError) as exc:
        raise AppError("VALIDATION_ERROR", "Invalid cursor", status=422,
                       details={"field": "cursor"}) from exc


async def paginate_by_name(db: AsyncSession, stmt: Select, model, page: PageParams) -> dict:
    """Keyset pagination ordered by (lower(name), id)."""
    sort_key = func.lower(model.name)
    if page.cursor:
        key, row_id = decode_cursor(page.cursor)
        stmt = stmt.where(tuple_(sort_key, model.id) > tuple_(key, row_id))
    # The sort key comes back from Postgres so cursor comparison uses the same lower().
    stmt = stmt.add_columns(sort_key).order_by(sort_key, model.id).limit(page.limit + 1)
    results = (await db.execute(stmt)).all()
    next_cursor = None
    if len(results) > page.limit:
        results = results[: page.limit]
        last, last_key = results[-1]
        next_cursor = encode_cursor(last_key, last.id)
    return {"rows": [row for row, _ in results], "next_cursor": next_cursor}
