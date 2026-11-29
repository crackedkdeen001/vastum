"""Email providers. ResendSender talks to the Resend HTTP API with async httpx."""
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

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
_RETRYABLE = {409, 429}


class ResendSender:
    def __init__(self, api_key: str, from_address: str,
                 base_url: str = "https://api.resend.com",
                 client: httpx.AsyncClient | None = None, timeout: float = 10.0):
        self._api_key = api_key
        self._from = from_address
        self._url = base_url.rstrip("/") + "/emails"
        self._client = client
        self._timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    def _scrub(self, text: str) -> str:
        if self._api_key:
            text = text.replace(self._api_key, "[redacted]")
        return text[:500]

    async def send(self, message: EmailMessage) -> SendOutcome:
        if not self.configured:
            return SendOutcome("not_configured", error="RESEND_API_KEY not set")
        try:
            response = await self._http().post(
                self._url,
                json={"from": self._from, "to": [message.to], "subject": message.subject,
                      "html": message.html, "text": message.text},
                headers={"Authorization": f"Bearer {self._api_key}",
                         "Idempotency-Key": message.idempotency_key},
                timeout=self._timeout,
            )
        except httpx.TransportError as exc:  # includes timeouts and connection errors
            return SendOutcome("retry", error=f"network error: {type(exc).__name__}")

        if response.is_success:
            return SendOutcome("sent", message_id=_json(response).get("id"))
        error = self._scrub(f"{response.status_code} {_provider_message(response)}")
        if response.status_code >= 500 or response.status_code in _RETRYABLE:
            return SendOutcome("retry", error=error,
                               retry_after=_retry_after(response.headers.get("retry-after")))
        return SendOutcome("fatal", error=error)


def _json(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _provider_message(response: httpx.Response) -> str:
    body = _json(response)
    return str(body.get("message") or body.get("name") or response.text or response.reason_phrase)


def _retry_after(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None
