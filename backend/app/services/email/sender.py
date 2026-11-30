"""Email providers. ResendSender sends through the official Resend Python SDK."""
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx
import resend
from resend.exceptions import ResendError

OutcomeKind = Literal["sent", "retry", "fatal", "not_configured"]


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    html: str
    text: str
    idempotency_key: str


@dataclass(frozen=True)
class SendOutcome:
    kind: OutcomeKind
    message_id: str | None = None
    error: str | None = None
    retry_after: float | None = None


class EmailSender(Protocol):
    configured: bool

    async def send(self, message: EmailMessage) -> SendOutcome: ...


# 409: Resend is still processing a request with the same idempotency key.
# 429: rate limited. 5xx (including the SDK's network/timeout errors): try again later.
_RETRYABLE = {409, 429}


class ResendSender:
    """Sends through the official Resend SDK (async). It only translates the SDK's result
    or exception into a SendOutcome for the outbox (BE-MAIL-02..05)."""

    def __init__(self, api_key: str, from_address: str,
                 base_url: str = "https://api.resend.com",
                 client: httpx.AsyncClient | None = None, timeout: float = 10.0):
        self._api_key = api_key
        self._from = from_address
        self._base_url = base_url.rstrip("/")
        # One shared connection pool for all sends; tests inject a mocked transport here.
        self._http = resend.HTTPXClient(
            timeout=int(timeout), client=client or httpx.AsyncClient(timeout=timeout))

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _scrub(self, text: str) -> str:
        if self._api_key:
            text = text.replace(self._api_key, "[redacted]")
        return text[:500]

    async def send(self, message: EmailMessage) -> SendOutcome:
        if not self.configured:
            return SendOutcome("not_configured", error="RESEND_API_KEY not set")
        # The SDK keeps its settings at module level; this process sends through one account.
        resend.api_key = self._api_key
        resend.api_url = self._base_url
        resend.default_async_http_client = self._http
        params: resend.Emails.SendParams = {
            "from": self._from, "to": [message.to], "subject": message.subject,
            "html": message.html, "text": message.text}
        options: resend.Emails.SendOptions = {"idempotency_key": message.idempotency_key}
        try:
            response = await resend.Emails.send_async(params, options)
        except ResendError as exc:
            status = _status(exc.code)
            error = self._scrub(f"{status or exc.error_type} {exc.message}")
            if status >= 500 or status in _RETRYABLE:
                return SendOutcome("retry", error=error,
                                   retry_after=_retry_after((exc.headers or {}).get("retry-after")))
            return SendOutcome("fatal", error=error)
        return SendOutcome("sent", message_id=response.get("id"))


def _status(code: str | int) -> int:
    try:
        return int(code)
    except (TypeError, ValueError):
        return 500  # unknown failure: treat as temporary


def _retry_after(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None
