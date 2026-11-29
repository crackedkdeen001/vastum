"""Wiring: the configured sender, the post-request kick, and the periodic worker."""
import logging
import uuid
from collections.abc import Callable
from functools import lru_cache

from fastapi import BackgroundTasks

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.services.email.outbox import process_due
from app.services.email.sender import EmailSender, ResendSender

log = logging.getLogger("app.email")


@lru_cache
def get_email_sender() -> EmailSender:
    s = get_settings()
    return ResendSender(api_key=s.resend_api_key, from_address=s.email_from,
                        base_url=s.resend_base_url)


async def deliver_one(outbox_id: uuid.UUID) -> None:
    """First delivery attempt, run right after the request that queued the email."""
    try:
        async with SessionLocal() as db:
            await process_due(db, get_email_sender(), only_id=outbox_id)
    except Exception:  # the worker will pick it up; never surface to the request
        log.exception("immediate delivery of outbox %s failed", outbox_id)


async def run_outbox_worker() -> None:
    """Periodic job (BE-MAIL-01): retries, recovery and anything the kick missed."""
    try:
        async with SessionLocal() as db:
            while await process_due(db, get_email_sender()):
                pass
    except Exception:
        log.exception("outbox worker run failed")


def get_outbox_trigger(background_tasks: BackgroundTasks) -> Callable[[uuid.UUID], None]:
    def trigger(outbox_id: uuid.UUID) -> None:
        background_tasks.add_task(deliver_one, outbox_id)
    return trigger
