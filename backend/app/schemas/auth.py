import uuid
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import ORMModel, StrictModel, UTCDateTime

Role = Literal["admin", "logger", "viewer"]


class FacilityOut(ORMModel):
    id: uuid.UUID
    name: str
    state: str | None
    lga: str | None
    timezone: str
    currency: str
    system_code: str | None
    created_at: UTCDateTime


class UserOut(ORMModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    full_name: str
    email: str
    role: Role
    is_active: bool
    created_at: UTCDateTime


class MeOut(UserOut):
    facility: FacilityOut


class _EmailNormalised(StrictModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class RegisterIn(_EmailNormalised):
    facility_name: str = Field(min_length=1, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(_EmailNormalised):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshIn(StrictModel):
    refresh_token: str


class RegisterOut(ORMModel):
    user: UserOut
    facility: FacilityOut
    access_token: str
    refresh_token: str


class LoginOut(ORMModel):
    user: UserOut
    access_token: str
    refresh_token: str


class AccessTokenOut(ORMModel):
    access_token: str


class InviteIn(_EmailNormalised):
    email: EmailStr
    role: Role
    full_name: str | None = Field(None, min_length=1, max_length=200)


class InvitePreviewOut(ORMModel):
    email: str
    role: Role
    full_name: str | None
    facility_name: str
    expires_at: UTCDateTime


class AcceptInviteIn(StrictModel):
    token: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(None, min_length=1, max_length=200)


class DeliveryOut(ORMModel):
    status: str
    attempts: int
    last_error: str | None
    next_attempt_at: UTCDateTime | None
    sent_at: UTCDateTime | None


class InviteStatusOut(ORMModel):
    id: uuid.UUID
    email: str
    role: Role
    full_name: str | None
    status: Literal["PENDING", "ACCEPTED", "EXPIRED", "REVOKED"]
    expires_at: UTCDateTime
    created_at: UTCDateTime
    accepted_at: UTCDateTime | None
    invited_by: uuid.UUID
    delivery: DeliveryOut | None
