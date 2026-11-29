"""Log hygiene (BE-MAIL-08): invite tokens in request paths never reach the logs."""
import logging
import re

_INVITE_PATH = re.compile(r"(/auth/invites/)[^\s?\"'#]+(\?[^\s\"']*)?")


def _redact(value):
    return _INVITE_PATH.sub(r"\1[redacted]", value) if isinstance(value, str) else value


class RedactInviteTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_redact(a) for a in record.args)
        return True


def install_log_filters() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactInviteTokens) for f in access.filters):
        access.addFilter(RedactInviteTokens())

    # Application logs (app.*) at INFO to stderr, which Render captures. Uvicorn only
    # configures its own loggers, so without this our INFO lines would be dropped.
    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.INFO)
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s [%(name)s] %(message)s"))
        handler.addFilter(RedactInviteTokens())
        app_logger.addHandler(handler)
