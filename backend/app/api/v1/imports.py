"""BE-API-28/29/30/30a: upload, preview (dry run), commit, report."""
import hashlib
import logging
import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AdminOnly
from app.core.errors import AppError
from app.models.import_job import ImportJob
from app.models.user import User
from app.schemas.imports import ImportJobOut, PreviewIn, PreviewOut, UploadOut
from app.services.imports.mapping import ColumnMapping, suggest_mapping, validate_mapping
from app.services.imports.reader import MAX_BYTES, file_error, read_file
from app.services.imports.rows import json_value
from app.services.imports.runner import report_entries, run_import
from app.services.ledger import Actor

router = APIRouter(tags=["imports"])
log = logging.getLogger("app.imports")
PREVIEW_ROWS = 50


async def _own_job(db: AsyncSession, job_id: uuid.UUID, admin: User) -> ImportJob:
    job = await db.get(ImportJob, job_id)
    if job is None or job.facility_id != admin.facility_id:
        raise AppError("NOT_FOUND", "Import not found", status=404)
    return job


def _actor(user: User) -> Actor:
    return Actor(user_id=user.id, facility_id=user.facility_id, role=user.role)


@router.post("/imports", status_code=201, response_model=UploadOut)
async def upload(file: UploadFile, admin: User = AdminOnly, db: AsyncSession = Depends(get_db)):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise file_error("Files can be at most 5 MB", status=413)
    name = (file.filename or "upload").rsplit("/", 1)[-1][:255]
    parsed = read_file(name, data)
    job = ImportJob(facility_id=admin.facility_id, created_by=admin.id, file_name=name,
                    file_type=parsed.file_type, file_hash=hashlib.sha256(data).hexdigest(),
                    file_data=data, sheet_name=parsed.sheet_name, header_row=parsed.header_row,
                    columns=parsed.columns, rows_total=len(parsed.rows), column_mapping={},
                    status="PENDING", errors=[], warnings=[])
    db.add(job)
    await db.commit()
    await db.refresh(job)
    return UploadOut(
        **ImportJobOut.model_validate(job).model_dump(),
        sample_rows=[[json_value(v) for v in r.values] for r in parsed.rows[:20]],
        suggested_mapping=suggest_mapping(parsed.columns))


@router.get("/imports/{job_id}", response_model=ImportJobOut)
async def get_import(job_id: uuid.UUID, admin: User = AdminOnly,
                     db: AsyncSession = Depends(get_db)):
    return ImportJobOut.model_validate(await _own_job(db, job_id, admin))


@router.post("/imports/{job_id}/preview", response_model=PreviewOut)
async def preview(job_id: uuid.UUID, body: PreviewIn, admin: User = AdminOnly,
                  db: AsyncSession = Depends(get_db)):
    """Exact dry run of every row inside a savepoint that is always rolled back."""
    job = await _own_job(db, job_id, admin)
    if job.status == "COMPLETED":
        raise AppError("VALIDATION_ERROR", "This import has already been committed", status=409)
    parsed = read_file(job.file_name, job.file_data)
    mapping = validate_mapping(body.column_mapping, parsed.columns)
    file_name, file_hash = job.file_name, job.file_hash

    savepoint = await db.begin_nested()
    try:
        result = await run_import(db, actor=_actor(admin), file_name=file_name,
                                  file_hash=file_hash, parsed=parsed, mapping=mapping,
                                  dry_run=True)
    finally:
        await savepoint.rollback()

    job = await db.get(ImportJob, job_id, populate_existing=True)
    job.column_mapping = mapping.model_dump()
    job.status = "PREVIEWED"
    await db.commit()
    return PreviewOut(
        id=job_id, status="PREVIEWED", will_create=result.will_create,
        totals={"rows_total": len(parsed.rows), "valid": result.count("VALID"),
                "invalid": result.count("INVALID"), "duplicate": result.count("DUPLICATE"),
                "warned": result.warned},
        rows=[asdict(o) for o in result.outcomes[:PREVIEW_ROWS]])


@router.post("/imports/{job_id}/commit", response_model=ImportJobOut)
async def commit(job_id: uuid.UUID, admin: User = AdminOnly, db: AsyncSession = Depends(get_db)):
    job = await _own_job(db, job_id, admin)
    if job.status == "COMPLETED":
        return ImportJobOut.model_validate(job)  # same report, nothing re-imported
    if job.status == "PENDING":
        raise AppError("VALIDATION_ERROR", "Preview the import before committing it",
                       status=409)
    parsed = read_file(job.file_name, job.file_data)
    mapping = ColumnMapping.model_validate(job.column_mapping)
    file_name, file_hash = job.file_name, job.file_hash
    try:
        result = await run_import(db, actor=_actor(admin), file_name=file_name,
                                  file_hash=file_hash, parsed=parsed, mapping=mapping,
                                  dry_run=False)
    except Exception:
        log.exception("import %s failed during commit", job_id)
        await db.rollback()
        job = await db.get(ImportJob, job_id, populate_existing=True)
        job.status = "FAILED"
        job.errors = [{"row": None, "code": "INTERNAL_ERROR", "values": {},
                       "message": "The import stopped unexpectedly. Commit again to resume; "
                                  "rows already imported will be skipped."}]
        await db.commit()
        return ImportJobOut.model_validate(job)

    errors, warnings = report_entries(result)
    job = await db.get(ImportJob, job_id, populate_existing=True)
    job.status = "COMPLETED"
    job.rows_imported = result.count("VALID")
    job.rows_rejected = result.count("INVALID")
    job.rows_duplicate = result.count("DUPLICATE")
    job.rows_warned = result.warned
    job.errors, job.warnings = errors, warnings
    job.completed_at = datetime.now(UTC)
    job.file_data = None  # BE-DM-08: the file is not kept once the import is done
    await db.commit()
    await db.refresh(job)
    return ImportJobOut.model_validate(job)
