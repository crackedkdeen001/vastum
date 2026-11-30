"""Transactional email outbox worker (BE-MAIL-01, 03..07).

Rows are written in the same transaction as the thing that needs the email (an
invitation), then delivered here: by a background task right after the request, and
by a periodic worker that also picks up retries and recovers rows a crash left behind.
"""
import logging
import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import DecryptionError, decrypt
from app.models.facility import Facility
from app.models.invite import EmailOutbox, Invitation
from app.models.user import User
from app.services.email.backoff import MAX_ATTEMPTS, retry_delay
from app.services.email.sender import EmailMessage, EmailSender
from app.services.email.templates import render_invite

log = logging.getLogger("app.email")

STALE_AFTER = timedelta(minutes=5)              # BE-MAIL-06
NOT_CONFIGURED_RECHECK = timedelta(seconds=60)  # key removed mid-delivery
_warned_not_configured = False

__all__ = ["MAX_ATTEMPTS", "cancel_for_invitation", "invite_link", "process_due"]


def invite_link(token: str) -> str:
    return f"{get_settings().frontend_url.rstrip('/')}/invite/accept?token={token}"


def _finish(row: EmailOutbox, status: str, now: datetime) -> None:
    row.status = status
    row.locked_at = None
    row.payload_encrypted = None  # secrets wiped once finished (BE-DM-16)
    if status == "SENT":
        row.sent_at = now


async def cancel_for_invitation(db: AsyncSession, invitation_id: uuid.UUID) -> None:
    """BE-MAIL-07: unsent email for an accepted or revoked invite is cancelled."""
    await db.execute(
        update(EmailOutbox)
        .where(EmailOutbox.invitation_id == invitation_id, EmailOutbox.status == "PENDING")
        .values(status="CANCELLED", payload_encrypted=None, locked_at=None))


async def process_due(db: AsyncSession, sender: EmailSender, *, now: datetime | None = None,
                      rng: random.Random | None = None, only_id: uuid.UUID | None = None,
                      limit: int = 20) -> int:
    """Deliver due outbox rows. Returns how many rows were claimed."""
    global _warned_not_configured
    now = now or datetime.now(UTC)
    rng = rng or random.Random()

    # BE-MAIL-06: a row stuck in SENDING (crash, restart, sleep) goes back to the queue.
    await db.execute(
        update(EmailOutbox)
        .where(EmailOutbox.status == "SENDING", EmailOutbox.locked_at < now - STALE_AFTER)
        .values(status="PENDING", locked_at=None))

    due = (select(EmailOutbox.id)
           .where(EmailOutbox.status == "PENDING", EmailOutbox.next_attempt_at <= now)
           .order_by(EmailOutbox.next_attempt_at).limit(limit)
           .with_for_update(skip_locked=True))  # BE-MAIL-01: workers never share a row
    if only_id is not None:
        due = due.where(EmailOutbox.id == only_id)

    if not sender.configured:
        # BE-MAIL-05: leave rows untouched (no attempts used, nothing rescheduled), so any
        # configured instance can still send them, and they go out once a key is set.
        waiting = len(list(await db.scalars(due)))
        if waiting and not _warned_not_configured:
            log.warning("RESEND_API_KEY not set; %d email(s) waiting in the outbox", waiting)
            _warned_not_configured = True
        await db.commit()
        return 0

    ids = list(await db.scalars(due))
    if ids:
        await db.execute(update(EmailOutbox).where(EmailOutbox.id.in_(ids))
                         .values(status="SENDING", locked_at=now))
    await db.commit()
    for row_id in ids:
        try:
            await _deliver(db, sender, row_id, now, rng)
        except Exception as exc:  # one bad row must never stop the others
            log.exception("email delivery crashed: outbox=%s", row_id)
            await db.rollback()
            await _retry_after_crash(db, row_id, now, rng, exc)
    return len(ids)


async def _retry_after_crash(db: AsyncSession, row_id: uuid.UUID, now: datetime,
                             rng: random.Random, exc: Exception) -> None:
    """An unexpected error counts as a failed attempt and is retried with backoff."""
    row = await db.get(EmailOutbox, row_id, populate_existing=True)
    if row is None:
        return
    row.attempts += 1
    row.last_error = f"unexpected {type(exc).__name__}"  # no message: it could echo secrets
    if row.attempts >= MAX_ATTEMPTS:
        _finish(row, "FAILED", now)
    else:
        row.status, row.locked_at = "PENDING", None
        row.next_attempt_at = now + retry_delay(row.attempts, rng)
    await db.commit()


async def _deliver(db: AsyncSession, sender: EmailSender, row_id: uuid.UUID, now: datetime,
                   rng: random.Random) -> None:
    row = await db.get(EmailOutbox, row_id, populate_existing=True)
    invitation = (await db.get(Invitation, row.invitation_id, populate_existing=True)
                  if row.invitation_id else None)
    if invitation is None or invitation.status_at(now) != "PENDING" or not row.payload_encrypted:
        _finish(row, "CANCELLED", now)  # BE-MAIL-07
        await db.commit()
        return

    try:
        token = decrypt(row.payload_encrypted)
    except DecryptionError:
        # Encrypted with a key this server no longer has: retrying cannot help.
        row.last_error = ("The invite link could not be decrypted (the encryption key "
                          "changed). Re-send the invite.")
        _finish(row, "FAILED", now)
        log.error("email failed: outbox=%s cannot be decrypted", row.id)
        await db.commit()
        return
    facility = await db.get(Facility, invitation.facility_id)
    inviter = await db.get(User, invitation.invited_by)
    subject, html, text = render_invite(
        facility_name=facility.name, inviter_name=inviter.full_name if inviter else "An admin",
        role=invitation.role, link=invite_link(token), expires_at=invitation.expires_at)
    await db.commit()  # do not hold a transaction open across the HTTP call

    outcome = await sender.send(EmailMessage(to=row.to_email, subject=subject, html=html,
                                             text=text, idempotency_key=str(row.id)))

    if outcome.kind == "not_configured":  # key removed mid-run
        row.status, row.locked_at = "PENDING", None
        row.next_attempt_at = now + NOT_CONFIGURED_RECHECK
        row.last_error = "RESEND_API_KEY not set"
        await db.commit()
        return

    row.attempts += 1
    row.last_error = (outcome.error or "").replace(token, "[redacted]")[:500] or None
    if outcome.kind == "sent":
        row.provider_message_id = outcome.message_id
        _finish(row, "SENT", now)
        log.info("email sent: outbox=%s provider_id=%s", row.id, outcome.message_id)
    elif outcome.kind == "retry" and row.attempts < MAX_ATTEMPTS:
        row.status, row.locked_at = "PENDING", None
        row.next_attempt_at = now + retry_delay(row.attempts, rng, outcome.retry_after)
        log.warning("email retry scheduled: outbox=%s attempt=%d next=%s error=%s",
                    row.id, row.attempts, row.next_attempt_at.isoformat(), row.last_error)
    else:
        _finish(row, "FAILED", now)
        log.error("email failed: outbox=%s attempts=%d error=%s", row.id, row.attempts,
                  row.last_error)
    await db.commit()
