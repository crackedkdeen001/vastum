"""BE-MAIL-01, 03..07: the outbox worker (process_due) with a scripted sender."""
import logging
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.invite import EmailOutbox, Invitation
from app.services.email import outbox as outbox_module
from app.services.email.outbox import MAX_ATTEMPTS, process_due
from tests.support.email_fakes import FakeSender, fatal, retry, sent
from tests.support.invite_helpers import invited_token

RNG = random.Random(7)


async def _row(db, inv_id) -> EmailOutbox:
    row = await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == inv_id))
    await db.refresh(row)
    return row


async def test_be_mail_01_due_invite_is_sent_and_payload_wiped(client, db, admin_headers,
                                                               facility):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers, full_name="Ngozi")
    sender = FakeSender(sent())

    # Act
    processed = await process_due(db, sender, rng=RNG)

    # Assert
    assert processed == 1
    row = await _row(db, inv_id)
    assert (row.status, row.provider_message_id, row.attempts) == ("SENT", "re_123", 1)
    assert row.sent_at is not None and row.payload_encrypted is None
    message = sender.sent[0]
    assert message.to == "nurse@example.com"
    assert facility.name in message.subject
    link = f"http://localhost:5173/invite/accept?token={token}"
    assert link in message.html and link in message.text
    assert message.idempotency_key == str(row.id)  # BE-MAIL-02


async def test_be_mail_03_retryable_failure_backs_off(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    now = datetime.now(UTC)

    # Act
    await process_due(db, FakeSender(retry()), now=now, rng=RNG)

    # Assert
    row = await _row(db, inv_id)
    assert (row.status, row.attempts) == ("PENDING", 1)
    assert "503" in row.last_error
    assert now + timedelta(seconds=15) <= row.next_attempt_at <= now + timedelta(seconds=30)
    assert row.payload_encrypted is not None  # still needed for the next attempt


async def test_be_mail_03_rows_not_yet_due_are_left_alone(client, db, admin_headers):
    # Arrange
    await invited_token(client, db, admin_headers)
    now = datetime.now(UTC)
    await process_due(db, FakeSender(retry()), now=now, rng=RNG)
    sender = FakeSender(sent())

    # Act
    processed = await process_due(db, sender, now=now + timedelta(seconds=1), rng=RNG)

    # Assert
    assert processed == 0 and sender.sent == []


async def test_be_mail_03_retry_after_header_is_honoured(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    now = datetime.now(UTC)

    # Act
    await process_due(db, FakeSender(retry("429 rate limited", retry_after=120)), now=now,
                      rng=RNG)

    # Assert
    row = await _row(db, inv_id)
    assert row.next_attempt_at == now + timedelta(seconds=120)


async def test_be_mail_03_gives_up_after_max_attempts(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    sender = FakeSender(retry())
    now = datetime.now(UTC)

    # Act
    for _ in range(MAX_ATTEMPTS):
        await process_due(db, sender, now=now, rng=RNG)
        now += timedelta(hours=2)

    # Assert
    row = await _row(db, inv_id)
    assert (row.status, row.attempts, row.payload_encrypted) == ("FAILED", MAX_ATTEMPTS, None)
    assert len(sender.sent) == MAX_ATTEMPTS


async def test_be_mail_04_permanent_failure_is_not_retried(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)

    # Act
    await process_due(db, FakeSender(fatal()), rng=RNG)

    # Assert
    row = await _row(db, inv_id)
    assert (row.status, row.attempts, row.payload_encrypted) == ("FAILED", 1, None)
    assert "not verified" in row.last_error


async def test_be_mail_05_missing_api_key_keeps_email_queued_without_using_attempts(
        client, db, admin_headers, caplog, monkeypatch):
    # Arrange
    monkeypatch.setattr(outbox_module, "_warned_not_configured", False)
    inv_id, _ = await invited_token(client, db, admin_headers)
    before = await _row(db, inv_id)
    due_at = before.next_attempt_at
    now = datetime.now(UTC)
    caplog.set_level(logging.WARNING, logger="app.email")

    # Act
    await process_due(db, FakeSender(configured=False), now=now, rng=RNG)
    await process_due(db, FakeSender(configured=False), now=now + timedelta(minutes=2), rng=RNG)

    # Assert
    row = await _row(db, inv_id)
    assert (row.status, row.attempts, row.next_attempt_at) == ("PENDING", 0, due_at)
    warnings = [r for r in caplog.records if "RESEND_API_KEY" in r.getMessage()]
    assert len(warnings) == 1


async def test_regression_unconfigured_worker_does_not_delay_a_configured_one(
        client, db, admin_headers):
    # Bug (found live): a second app instance without RESEND_API_KEY kept pushing due rows
    # a minute into the future, starving the instance that could actually send them.
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    now = datetime.now(UTC)
    await process_due(db, FakeSender(configured=False), now=now, rng=RNG)

    # Act: a configured worker runs a moment later
    sender = FakeSender(sent())
    await process_due(db, sender, now=now + timedelta(seconds=1), rng=RNG)

    # Assert
    assert len(sender.sent) == 1
    assert (await _row(db, inv_id)).status == "SENT"


async def test_be_mail_05_queued_email_goes_out_once_key_is_configured(client, db,
                                                                       admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    now = datetime.now(UTC)
    await process_due(db, FakeSender(configured=False), now=now, rng=RNG)

    # Act
    await process_due(db, FakeSender(sent()), now=now + timedelta(minutes=1), rng=RNG)

    # Assert
    assert (await _row(db, inv_id)).status == "SENT"


async def test_be_mail_06_row_stuck_in_sending_is_recovered(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    row = await _row(db, inv_id)
    now = datetime.now(UTC)
    row.status, row.locked_at = "SENDING", now - timedelta(minutes=6)
    await db.flush()

    # Act
    await process_due(db, FakeSender(sent()), now=now, rng=RNG)

    # Assert
    assert (await _row(db, inv_id)).status == "SENT"


async def test_be_mail_06_recent_sending_row_is_not_touched(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    row = await _row(db, inv_id)
    now = datetime.now(UTC)
    row.status, row.locked_at = "SENDING", now - timedelta(minutes=1)
    await db.flush()
    sender = FakeSender(sent())

    # Act
    await process_due(db, sender, now=now, rng=RNG)

    # Assert
    assert sender.sent == []
    assert (await _row(db, inv_id)).status == "SENDING"


async def test_be_mail_07_email_for_expired_invite_is_cancelled(client, db, admin_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)
    (await db.get(Invitation, inv_id)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db.flush()
    sender = FakeSender(sent())

    # Act
    await process_due(db, sender, rng=RNG)

    # Assert
    row = await _row(db, inv_id)
    assert (row.status, row.payload_encrypted) == ("CANCELLED", None)
    assert sender.sent == []


async def test_be_mail_01_only_id_processes_just_that_row(client, db, admin_headers):
    # Arrange
    first_id, _ = await invited_token(client, db, admin_headers, email="a@example.com")
    second_id, _ = await invited_token(client, db, admin_headers, email="b@example.com")
    target = await _row(db, second_id)

    # Act
    await process_due(db, FakeSender(sent()), only_id=target.id, rng=RNG)

    # Assert
    assert (await _row(db, first_id)).status == "PENDING"
    assert (await _row(db, second_id)).status == "SENT"


async def test_be_mail_08_failure_message_never_contains_the_token(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers)

    # Act
    await process_due(db, FakeSender(retry(f"echoed body with {token}")), rng=RNG)

    # Assert
    assert token not in (await _row(db, inv_id)).last_error
