"""BE-MAIL-08: invite tokens in request paths are redacted from access logs."""
import logging

from app.core.logging import RedactInviteTokens


def _access_record(path: str) -> logging.LogRecord:
    # Same shape uvicorn.access uses.
    return logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1,
                             '%s - "%s %s HTTP/%s" %d',
                             ("127.0.0.1:5000", "GET", path, "1.1", 200), None)


def test_be_mail_08_invite_token_path_is_redacted():
    # Arrange
    record = _access_record("/api/v1/auth/invites/SeCrEtToKeN123?utm=x")

    # Act
    RedactInviteTokens().filter(record)

    # Assert
    message = record.getMessage()
    assert "SeCrEtToKeN123" not in message
    assert "/api/v1/auth/invites/[redacted]" in message


def test_be_mail_08_other_paths_are_untouched():
    # Arrange
    record = _access_record("/api/v1/items?search=gloves")

    # Act
    RedactInviteTokens().filter(record)

    # Assert
    assert "/api/v1/items?search=gloves" in record.getMessage()


def test_be_mail_08_filter_is_installed_on_uvicorn_access_logger():
    # Arrange
    from app.main import create_app

    # Act
    create_app()

    # Assert
    assert any(isinstance(f, RedactInviteTokens)
               for f in logging.getLogger("uvicorn.access").filters)


def test_regression_app_info_logs_are_emitted_under_uvicorn():
    # Bug (found live): app.* loggers had no handler, so INFO lines such as the
    # item-level count entry (BE-RULE-02) and "email sent" were silently dropped.
    # Arrange
    from app.main import create_app

    # Act
    create_app()

    # Assert
    app_logger = logging.getLogger("app")
    assert app_logger.getEffectiveLevel() <= logging.INFO
    assert app_logger.handlers
    assert logging.getLogger("app.ledger").isEnabledFor(logging.INFO)
