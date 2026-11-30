import uuid
from typing import Any

from pydantic import BaseModel

from app.schemas.common import ORMModel, UTCDateTime
from app.services.imports.mapping import ColumnMapping


class ImportJobOut(ORMModel):
    """BE-DM-08 report. The uploaded file itself is never returned."""
    id: uuid.UUID
    file_name: str
    file_type: str
    sheet_name: str | None
    status: str
    columns: list[str]
    column_mapping: dict[str, Any]
    rows_total: int
    rows_imported: int
    rows_rejected: int
    rows_duplicate: int
    rows_warned: int
    errors: list[dict]
    warnings: list[dict]
    created_at: UTCDateTime
    completed_at: UTCDateTime | None


class UploadOut(ImportJobOut):
    """BE-API-28: the job plus the first 20 rows and a suggested mapping."""
    sample_rows: list[list[Any]]
    suggested_mapping: dict[str, str]


class PreviewIn(BaseModel):
    column_mapping: ColumnMapping


class RowResult(BaseModel):
    row: int
    status: str
    code: str | None
    message: str | None
    warnings: list[dict]
    values: dict[str, Any]


class PreviewOut(BaseModel):
    id: uuid.UUID
    status: str
    totals: dict[str, int]
    rows: list[RowResult]
    will_create: dict[str, list[str]]
