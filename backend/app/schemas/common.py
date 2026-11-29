from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict


def _to_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


# BE-0: times are stored in UTC and returned as ISO 8601 with offset. Normalising every
# outgoing timestamp to UTC means the same instant always serialises identically,
# whatever offset the client sent or the DB session's time zone.
UTCDateTime = Annotated[datetime, AfterValidator(_to_utc)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
