"""Encryption at rest (app/core/crypto.py)."""
import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.core.crypto import DecryptionError, make_cipher

JWT = "x" * 40


def _settings(app_key: str = "") -> Settings:
    return Settings(jwt_secret=JWT, app_encryption_key=app_key, _env_file=None)


def test_encrypt_decrypt_round_trip():
    # Arrange
    cipher = make_cipher(_settings(Fernet.generate_key().decode()))

    # Act
    token = cipher.encrypt("secret-link-token")

    # Assert
    assert "secret-link-token" not in token
    assert cipher.decrypt(token) == "secret-link-token"


def test_regression_tokens_made_before_app_key_was_set_still_decrypt():
    # Bug (Render logs): invites queued before APP_ENCRYPTION_KEY was set were encrypted
    # with the key derived from JWT_SECRET; once the key was set they raised InvalidToken.
    # Arrange
    before = make_cipher(_settings()).encrypt("queued-before-the-key")
    after = make_cipher(_settings(Fernet.generate_key().decode()))

    # Act
    plaintext = after.decrypt(before)

    # Assert
    assert plaintext == "queued-before-the-key"


def test_new_tokens_use_the_configured_app_key():
    # Arrange
    key = Fernet.generate_key().decode()

    # Act
    token = make_cipher(_settings(key)).encrypt("new")

    # Assert
    assert Fernet(key).decrypt(token.encode()) == b"new"


@pytest.mark.parametrize("ciphertext", ["not-a-token",
                                        Fernet(Fernet.generate_key()).encrypt(b"x").decode()])
def test_undecryptable_text_raises_decryption_error(ciphertext):
    # Arrange
    cipher = make_cipher(_settings(Fernet.generate_key().decode()))

    # Act / Assert
    with pytest.raises(DecryptionError):
        cipher.decrypt(ciphertext)
