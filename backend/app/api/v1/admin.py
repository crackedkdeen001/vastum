"""BE-API-40 facility details; BE-API-41/42 user management; BE-API-43 invite list."""
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AdminOnly, AnyRole
from app.core.errors import AppError
from app.core.pagination import PageParams, keyset_page
from app.models.facility import Facility
from app.models.invite import Invitation
from app.models.user import User
from app.schemas.admin import FacilityPatch, InvitePage, UserPage, UserPatch
from app.schemas.auth import FacilityOut, InviteStatusOut, Role, UserOut

router = APIRouter()

InviteStatus = Literal["PENDING", "ACCEPTED", "EXPIRED", "REVOKED"]


# ---- BE-API-40 ----------------------------------------------------------------------------

@router.get("/facility", response_model=FacilityOut, tags=["facility"])
async def get_facility(user: User = AnyRole, db: AsyncSession = Depends(get_db)):
    return await db.get(Facility, user.facility_id)


@router.patch("/facility", response_model=FacilityOut, tags=["facility"])
async def update_facility(body: FacilityPatch, admin: User = AdminOnly,
                          db: AsyncSession = Depends(get_db)):
    facility = await db.get(Facility, admin.facility_id)
    for name in body.model_fields_set:
        setattr(facility, name, getattr(body, name))
    await db.commit()
    await db.refresh(facility)
    return facility


# ---- BE-API-41/42 -------------------------------------------------------------------------

@router.get("/users", response_model=UserPage, tags=["users"])
async def list_users(role: Role | None = None, is_active: bool | None = None,
                     page: PageParams = Depends(), admin: User = AdminOnly,
                     db: AsyncSession = Depends(get_db)):
    stmt = select(User).where(User.facility_id == admin.facility_id)
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    rows, next_cursor = await keyset_page(db, stmt, [func.lower(User.full_name), User.id],
                                          [str, uuid.UUID], page)
    return {"data": [row[0] for row in rows], "next_cursor": next_cursor}


@router.patch("/users/{user_id}", response_model=UserOut, tags=["users"])
async def update_user(user_id: uuid.UUID, body: UserPatch, admin: User = AdminOnly,
                      db: AsyncSession = Depends(get_db)):
    target = await db.get(User, user_id)
    if target is None or target.facility_id != admin.facility_id:
        raise AppError("NOT_FOUND", "User not found", status=404)
    steps_down = (body.role is not None and body.role != "admin") or body.is_active is False
    if steps_down and target.role == "admin" and target.is_active:
        # Lock the facility's active admins so two admins cannot demote each other at once:
        # the second request waits, then sees only the one admin left.
        admins = (await db.scalars(select(User.id).where(
            User.facility_id == admin.facility_id, User.role == "admin",
            User.is_active.is_(True)).with_for_update())).all()
        if len(admins) <= 1:
            raise AppError("LAST_ADMIN", "The facility must keep at least one active admin. "
                           "Make another user an admin first.", status=409)
    for name in body.model_fields_set:
        setattr(target, name, getattr(body, name))
    await db.commit()
    await db.refresh(target)
    return target


# ---- BE-API-43 ----------------------------------------------------------------------------

def _status_filter(status: str, now: datetime):
    open_ = and_(Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))
    return {
        "ACCEPTED": Invitation.accepted_at.is_not(None),
        "REVOKED": and_(Invitation.accepted_at.is_(None), Invitation.revoked_at.is_not(None)),
        "EXPIRED": and_(open_, Invitation.expires_at <= now),
        "PENDING": and_(open_, Invitation.expires_at > now),
    }[status]


@router.get("/users/invites", response_model=InvitePage, tags=["users"])
async def list_invites(status: InviteStatus | None = None, page: PageParams = Depends(),
                       admin: User = AdminOnly, db: AsyncSession = Depends(get_db)):
    now = datetime.now(UTC)
    stmt = select(Invitation).where(Invitation.facility_id == admin.facility_id)
    if status is not None:
        stmt = stmt.where(_status_filter(status, now))
    rows, next_cursor = await keyset_page(db, stmt, [Invitation.created_at, Invitation.id],
                                          [datetime.fromisoformat, uuid.UUID], page,
                                          descending=True)
    data = [InviteStatusOut(id=i.id, email=i.email, role=i.role, full_name=i.full_name,
                            status=i.status_at(now), expires_at=i.expires_at,
                            created_at=i.created_at, accepted_at=i.accepted_at,
                            invited_by=i.invited_by)
            for i in (row[0] for row in rows)]
    return {"data": data, "next_cursor": next_cursor}
