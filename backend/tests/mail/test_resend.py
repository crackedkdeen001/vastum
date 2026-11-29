"""ResendSender against a mocked Resend API (BE-MAIL-02..05)."""
import json

import httpx
import pytest

from app.services.email.sender import EmailMessage, ResendSender

KEY = "re_test_secret_key"
MESSAGE = EmailMessage(to="nurse@example.com", subject="Invite", html="<p>hi</p>", text="hi",
                       idempotency_key="row-123")


def _sender(handler, api_key=KEY) -> ResendSender:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return ResendSender(api_key=api_key, from_address="Vastum <invites@example.com>",
                        base_url="https://api.resend.test", client=client)


async def test_be_mail_02_request_shape_and_idempotency_key():
    # Arrange
    seen = {}

    def handler(request: httpx.Request):
        seen["request"] = request
        return httpx.Response(200, json={"id": "re_abc"})

    # Act
    outcome = await _sender(handler).send(MESSAGE)

    # Assert
    request = seen["request"]
    assert (request.method, str(request.url)) == ("POST", "https://api.resend.test/emails")
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["idempotency-key"] == "row-123"
    assert json.loads(request.content) == {
        "from": "Vastum <invites@example.com>", "to": ["nurse@example.com"],
        "subject": "Invite", "html": "<p>hi</p>", "text": "hi"}
    assert (outcome.kind, outcome.message_id) == ("sent", "re_abc")


@pytest.mark.parametrize("status", [500, 502, 503, 409])
async def test_be_mail_03_server_errors_and_idempotency_conflicts_are_retryable(status):
    # Arrange
    sender = _sender(lambda r: httpx.Response(status, json={"message": "try later"}))

    # Act
    outcome = await sender.send(MESSAGE)

    # Assert
    assert outcome.kind == "retry"
    assert str(status) in outcome.error


async def test_be_mail_03_rate_limit_carries_retry_after():
    # Arrange
    sender = _sender(lambda r: httpx.Response(429, headers={"retry-after": "7"},
                                              json={"message": "Too many requests"}))

    # Act
    outcome = await sender.send(MESSAGE)

    # Assert
    assert (outcome.kind, outcome.retry_after) == ("retry", 7.0)


@pytest.mark.parametrize("exc", [httpx.ConnectTimeout("t"), httpx.ConnectError("down"),
                                 httpx.ReadTimeout("slow")])
async def test_be_mail_03_network_failures_are_retryable(exc):
    # Arrange
    def handler(request):
        raise exc

    # Act
    outcome = await _sender(handler).send(MESSAGE)

    # Assert
    assert outcome.kind == "retry"


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
async def test_be_mail_04_client_errors_are_fatal_with_provider_message(status):
    # Arrange
    sender = _sender(lambda r: httpx.Response(
        status, json={"name": "validation_error", "message": "The domain is not verified"}))

    # Act
    outcome = await sender.send(MESSAGE)

    # Assert
    assert outcome.kind == "fatal"
    assert "not verified" in outcome.error and str(status) in outcome.error


async def test_be_mail_05_without_api_key_nothing_is_sent():
    # Arrange
    calls = []
    sender = _sender(lambda r: calls.append(r) or httpx.Response(200, json={"id": "x"}),
                     api_key="")

    # Act
    outcome = await sender.send(MESSAGE)

    # Assert
    assert outcome.kind == "not_configured"
    assert calls == [] and sender.configured is False


async def test_be_mail_08_api_key_never_appears_in_outcome_errors():
    # Arrange
    sender = _sender(lambda r: httpx.Response(401, text=f"bad key {KEY}"))

    # Act
    outcome = await sender.send(MESSAGE)

    # Assert
    assert KEY not in outcome.error
