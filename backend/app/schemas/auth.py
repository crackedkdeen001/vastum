import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, EmailStr, Field, field_validator
from pydantic_core import PydanticCustomError

from app.schemas.common import ORMModel, StrictModel, UTCDateTime

Role = Literal["admin", "logger", "viewer"]

PASSWORD_MIN_LENGTH = 8


def password_problems(password: str) -> list[str]:
    """BE-AUTH-01 policy: what a new password is missing (empty list = acceptable).

    "Special" is any character that is not a letter or digit, so punctuation,
    symbols and spaces all count.
    """
    problems = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    if not any(c.isupper() for c in password):
        problems.append("an uppercase letter")
    if not any(c.islower() for c in password):
        problems.append("a lowercase letter")
    if not any(c.isdigit() for c in password):
        problems.append("a number")
    if all(c.isalnum() for c in password):
        problems.append("a special character")
    return problems


def _check_password_policy(password: str) -> str:
    problems = password_problems(password)
    if problems:
        listed = problems[0] if len(problems) == 1 else (
            ", ".join(problems[:-1]) + " and " + problems[-1])
        raise PydanticCustomError("password_policy", "Password needs {requirements}",
                                  {"requirements": listed, "missing": problems})
    return password


# Used wherever a password is *set* (register, accept-invite). Login does not apply it,
# so accounts created before the policy can still sign in.
NewPassword = Annotated[str, Field(max_length=128), AfterValidator(_check_password_policy)]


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
    password: NewPassword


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


InviteRole = Literal["logger", "viewer"]  # admins are not invited (BE-API-05)


class InviteIn(_EmailNormalised):
    email: EmailStr
    role: InviteRole
    full_name: str | None = Field(None, min_length=1, max_length=200)


class InvitePreviewOut(ORMModel):
    email: str
    role: Role
    full_name: str | None
    facility_name: str
    expires_at: UTCDateTime


class AcceptInviteIn(StrictModel):
    token: str = Field(min_length=1, max_length=200)
    password: NewPassword
    full_name: str | None = Field(None, min_length=1, max_length=200)


class InviteCreatedOut(ORMModel):
    """BE-API-05: shown to the inviting admin once; the frontend writes the email around it."""
    id: uuid.UUID
    email: str
    mailto: str  # recipient only ("mailto:<invitee>"); the frontend appends subject and body
    role: Role
    full_name: str | None
    expires_at: UTCDateTime
    link: str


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
