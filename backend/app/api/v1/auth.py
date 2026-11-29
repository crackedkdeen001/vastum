"""BE-API-01..05."""
from fastapi import APIRouter, Depends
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
    generate_temporary_password,
    hash_password,
    hash_password_async,
    verify_password_async,
)
from app.models.facility import Facility
from app.models.user import User
from app.schemas.auth import (
    AccessTokenOut,
    FacilityOut,
    InviteIn,
    InviteOut,
    LoginIn,
    LoginOut,
    MeOut,
    RefreshIn,
    RegisterIn,
    RegisterOut,
    UserOut,
)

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


@router.post("/users/invite", status_code=201, response_model=InviteOut, tags=["users"])
async def invite(body: InviteIn, admin: User = AdminOnly, db: AsyncSession = Depends(get_db)):
    temporary_password = generate_temporary_password()
    user = User(facility_id=admin.facility_id, full_name=body.full_name, email=body.email,
                password_hash=await hash_password_async(temporary_password),
                role=body.role)
    await _add_user(db, user)
    await db.commit()
    await db.refresh(user)
    return InviteOut(user=UserOut.model_validate(user), temporary_password=temporary_password)
