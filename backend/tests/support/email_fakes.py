"""Test doubles for BE-MAIL: a scripted email sender and invite helpers."""
from app.services.email.sender import EmailMessage, SendOutcome


class FakeSender:
    """Returns scripted outcomes in order (the last one repeats) and records messages."""

    def __init__(self, *outcomes: SendOutcome, configured: bool = True):
        self.outcomes = list(outcomes) or [SendOutcome("sent", message_id="re_fake")]
        self.configured = configured
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> SendOutcome:
        if not self.configured:
            return SendOutcome("not_configured", error="RESEND_API_KEY not set")
        self.sent.append(message)
        return self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]


def sent() -> SendOutcome:
    return SendOutcome("sent", message_id="re_123")


def retry(error: str = "503 Service Unavailable", retry_after: float | None = None):
    return SendOutcome("retry", error=error, retry_after=retry_after)


def fatal(error: str = "The from domain is not verified"):
    return SendOutcome("fatal", error=error)
