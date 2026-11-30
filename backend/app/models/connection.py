import uuid
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, IdMixin, TimestampMixin


class DbConnection(IdMixin, TimestampMixin, FacilityMixin, Base):
    """BE-DM-13. A read-only link to a hospital's own PostgreSQL / MySQL stock table."""
    __tablename__ = "db_connection"
    __mapper_args__: ClassVar[dict] = {"eager_defaults": True}

    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("app_user.id"))
    name: Mapped[str] = mapped_column(String(200))
    db_type: Mapped[str] = mapped_column(String(16))
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer)
    database_name: Mapped[str] = mapped_column(String(255))
    username: Mapped[str] = mapped_column(String(255))
    password_encrypted: Mapped[str] = mapped_column(Text)
    source_table: Mapped[str] = mapped_column(String(255))
    column_mapping: Mapped[dict[str, Any]] = mapped_column(JSONB)
    key_columns: Mapped[list[str]] = mapped_column(JSONB)
    cursor_column: Mapped[str] = mapped_column(String(255))
    last_cursor: Mapped[dict | None] = mapped_column(JSONB)
    sync_interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class SyncRun(IdMixin, TimestampMixin, FacilityMixin, Base):
    """BE-DM-14. One sync of one connection."""
    __tablename__ = "sync_run"
    __mapper_args__: ClassVar[dict] = {"eager_defaults": True}

    connection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),
                                                     ForeignKey("db_connection.id"))
    trigger: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="RUNNING")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows_read: Mapped[int] = mapped_column(Integer, default=0)
    rows_imported: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    rows_duplicate: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list[dict]] = mapped_column(JSONB, default=list)
