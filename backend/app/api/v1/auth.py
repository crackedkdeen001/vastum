"""BE-API-01..05."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AdminOnly, AnyRole, load_active_user
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_password_async,
    verify_password_async,
)
from app.models.facility import Facility
from app.models.invite import Invitation
from app.models.user import User
from app.schemas.auth import (
    AcceptInviteIn,
    AccessTokenOut,
    DeliveryOut,
    FacilityOut,
    InviteIn,
    InvitePreviewOut,
    InviteStatusOut,
    LoginIn,
    LoginOut,
    MeOut,
    RefreshIn,
    RegisterIn,
    RegisterOut,
    UserOut,
)
from app.services.email.dispatch import get_outbox_trigger
from app.services.invites import accept_invite, create_invite, find_by_token, latest_delivery

router = APIRouter()

# Verified against when the email is unknown, so timing does not reveal which emails exist.
_DUMMY_HASH = hash_password("timing-equaliser")


def _email_taken() -> AppError:
    return AppError("VALIDATION_ERROR", "This email is already registered", status=409,
                    details={"field": "email"})


async def _add_user(db: AsyncSession, user: User) -> None:
    try:
        async with db.begin_nested():
            db.add(user)
            await db.flush()
    except IntegrityError as exc:  # uq_app_user_email on lower(email)
        raise _email_taken() from exc


@router.post("/auth/register", status_code=201, response_model=RegisterOut, tags=["auth"])
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)):
    facility = Facility(name=body.facility_name)
    db.add(facility)
    await db.flush()
    user = User(facility_id=facility.id, full_name=body.full_name, email=body.email,
                password_hash=await hash_password_async(body.password),
                role="admin")  # BE-AUTH-03
    await _add_user(db, user)
    await db.commit()
    await db.refresh(facility)
    await db.refresh(user)
    return RegisterOut(user=UserOut.model_validate(user),
                       facility=FacilityOut.model_validate(facility),
                       access_token=create_access_token(user),
                       refresh_token=create_refresh_token(user))


@router.post("/auth/login", response_model=LoginOut, tags=["auth"])
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(func.lower(User.email) == body.email))
    password_ok = await verify_password_async(
        user.password_hash if user else _DUMMY_HASH, body.password)
    if user is None or not password_ok or not user.is_active:
        raise AppError("UNAUTHORISED", "Email or password is incorrect", status=401)
    return LoginOut(user=UserOut.model_validate(user),
                    access_token=create_access_token(user),
                    refresh_token=create_refresh_token(user))


@router.post("/auth/refresh", response_model=AccessTokenOut, tags=["auth"])
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    claims = decode_token(body.refresh_token, "refresh")
    user = await load_active_user(db, claims["sub"])
    return AccessTokenOut(access_token=create_access_token(user))


@router.get("/me", response_model=MeOut, tags=["auth"])
async def me(user: User = AnyRole, db: AsyncSession = Depends(get_db)):
    facility = await db.get(Facility, user.facility_id)
    return MeOut(**UserOut.model_validate(user).model_dump(),
                 facility=FacilityOut.model_validate(facility))


@router.post("/users/invite", status_code=200, tags=["users"],
             response_class=Response, responses={200: {"description": "Invite queued"}})
async def invite(body: InviteIn, admin: User = AdminOnly, db: AsyncSession = Depends(get_db),
                 trigger=Depends(get_outbox_trigger)):
    """BE-API-05: empty 200; the email is sent in the background (BE-MAIL)."""
    invitation, outbox = await create_invite(db, admin, email=body.email, role=body.role,
                                             full_name=body.full_name)
    await db.commit()
    trigger(outbox.id)  # BE-MAIL-01: first attempt right after the response
    return Response(status_code=200,
                    headers={"Location": f"/api/v1/users/invites/{invitation.id}"})


@router.get("/auth/invites/{token}", response_model=InvitePreviewOut, tags=["auth"])
async def preview_invite(token: str, db: AsyncSession = Depends(get_db)):
    """BE-API-05a: what the accept page shows before the person sets a password."""
    invitation = await find_by_token(db, token)
    facility = await db.get(Facility, invitation.facility_id)
    return InvitePreviewOut(email=invitation.email, role=invitation.role,
                            full_name=invitation.full_name, facility_name=facility.name,
                            expires_at=invitation.expires_at)


@router.post("/auth/accept-invite", response_model=LoginOut, tags=["auth"])
async def accept(body: AcceptInviteIn, db: AsyncSession = Depends(get_db)):
    """BE-API-05b: single-use link -> account with the invited role, logged in."""
    user = await accept_invite(db, token=body.token, password=body.password,
                               full_name=body.full_name)
    await db.commit()
    await db.refresh(user)
    return LoginOut(user=UserOut.model_validate(user),
                    access_token=create_access_token(user),
                    refresh_token=create_refresh_token(user))


@router.get("/users/invites/{invitation_id}", response_model=InviteStatusOut, tags=["users"])
async def invite_status(invitation_id: uuid.UUID, admin: User = AdminOnly,
                        db: AsyncSession = Depends(get_db)):
    """BE-API-05c: invite state plus delivery state. Never includes the link or token."""
    invitation = await db.get(Invitation, invitation_id)
    if invitation is None or invitation.facility_id != admin.facility_id:
        raise AppError("NOT_FOUND", "Invite not found", status=404)
    delivery = await latest_delivery(db, invitation.id)
    return InviteStatusOut(
        id=invitation.id, email=invitation.email, role=invitation.role,
        full_name=invitation.full_name, status=invitation.status_at(datetime.now(UTC)),
        expires_at=invitation.expires_at, created_at=invitation.created_at,
        accepted_at=invitation.accepted_at, invited_by=invitation.invited_by,
        delivery=DeliveryOut.model_validate(delivery) if delivery else None)
