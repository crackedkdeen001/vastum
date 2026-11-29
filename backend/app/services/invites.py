"""Invite by email (BE-API-05, 05a, 05b; BE-DM-15)."""
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import encrypt
from app.core.errors import AppError
from app.core.security import hash_password_async
from app.models.invite import EmailOutbox, Invitation
from app.models.user import User
from app.services.email.outbox import cancel_for_invitation


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _email_taken() -> AppError:
    return AppError("VALIDATION_ERROR", "This email already has an account or a pending invite",
                    status=409, details={"field": "email"})


async def _email_has_account(db: AsyncSession, email: str) -> bool:
    return await db.scalar(select(User.id).where(func.lower(User.email) == email)) is not None


async def create_invite(db: AsyncSession, admin: User, *, email: str, role: str,
                        full_name: str | None, now: datetime | None = None
                        ) -> tuple[Invitation, EmailOutbox]:
    """Stores the invitation and its queued email in the caller's transaction."""
    now = now or datetime.now(UTC)
    if await _email_has_account(db, email):
        raise _email_taken()

    pending = await db.scalar(select(Invitation).where(
        Invitation.email == email, Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None)).with_for_update())
    if pending is not None:
        if pending.facility_id != admin.facility_id and pending.expires_at > now:
            raise _email_taken()
        # Re-invite (or an expired invite elsewhere): the old link stops working.
        pending.revoked_at = now
        await cancel_for_invitation(db, pending.id)
        await db.flush()

    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        facility_id=admin.facility_id, email=email, role=role, full_name=full_name,
        token_hash=hash_token(token), invited_by=admin.id,
        expires_at=now + timedelta(hours=get_settings().invite_ttl_hours))
    outbox = EmailOutbox(facility_id=admin.facility_id, kind="INVITE", to_email=email,
                         payload_encrypted=encrypt(token), next_attempt_at=now)
    try:
        async with db.begin_nested():
            db.add(invitation)
            await db.flush()
            outbox.invitation_id = invitation.id
            db.add(outbox)
            await db.flush()
    except IntegrityError as exc:  # concurrent invite for the same email
        raise _email_taken() from exc
    return invitation, outbox


async def find_by_token(db: AsyncSession, token: str, *, now: datetime | None = None,
                        lock: bool = False) -> Invitation:
    now = now or datetime.now(UTC)
    stmt = select(Invitation).where(Invitation.token_hash == hash_token(token))
    if lock:
        stmt = stmt.with_for_update()
    invitation = await db.scalar(stmt)
    status = invitation.status_at(now) if invitation else None
    if status == "EXPIRED":
        raise AppError("INVITE_EXPIRED", "This invite link has expired. Ask for a new one.",
                       status=400)
    if status != "PENDING":
        raise AppError("INVITE_INVALID", "This invite link is not valid or was already used.",
                       status=400)
    return invitation


async def accept_invite(db: AsyncSession, *, token: str, password: str,
                        full_name: str | None, now: datetime | None = None) -> User:
    now = now or datetime.now(UTC)
    invitation = await find_by_token(db, token, now=now, lock=True)
    name = full_name or invitation.full_name
    if not name:
        raise AppError("VALIDATION_ERROR", "Please enter your full name", status=422,
                       details={"field": "full_name"})
    if await _email_has_account(db, invitation.email):
        raise _email_taken()
    user = User(facility_id=invitation.facility_id, full_name=name, email=invitation.email,
                password_hash=await hash_password_async(password), role=invitation.role)
    try:
        async with db.begin_nested():
            db.add(user)
            await db.flush()
    except IntegrityError as exc:
        raise _email_taken() from exc
    invitation.accepted_at = now
    invitation.accepted_user_id = user.id
    await cancel_for_invitation(db, invitation.id)
    await db.flush()
    return user


async def latest_delivery(db: AsyncSession, invitation_id: uuid.UUID) -> EmailOutbox | None:
    return await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == invitation_id)
                           .order_by(EmailOutbox.created_at.desc()).limit(1))

