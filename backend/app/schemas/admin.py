"""BE-API-40…43: facility details, user management and the invite list."""
from pydantic import Field, model_validator

from app.schemas.auth import InviteStatusOut, Role, UserOut
from app.schemas.common import ORMModel, StrictModel


class _Patch(StrictModel):
    """At least one field; fields that cannot be cleared refuse an explicit null."""
    _not_null: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _check(self):
        if not self.model_fields_set:
            raise ValueError("Send at least one field to change")
        for name in self._not_null:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class FacilityPatch(_Patch):
    _not_null = ("name",)
    name: str | None = Field(None, min_length=1, max_length=200)
    state: str | None = Field(None, max_length=100)
    lga: str | None = Field(None, max_length=100)
    system_code: str | None = Field(None, max_length=32)


class UserPatch(_Patch):
    _not_null = ("role", "is_active")
    role: Role | None = None
    is_active: bool | None = None


class UserPage(ORMModel):
    data: list[UserOut]
    next_cursor: str | None


class InvitePage(ORMModel):
    data: list[InviteStatusOut]
    next_cursor: str | None
