"""Symmetric encryption for secrets at rest (Fernet: AES-128-CBC + HMAC)."""
import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import Settings, get_settings


class DecryptionError(Exception):
    """The ciphertext was made with a key the server no longer has (or is corrupt)."""


def _derived_key(settings: Settings) -> str:
    # The key used when APP_ENCRYPTION_KEY is not set: stable, derived from JWT_SECRET.
    digest = hashlib.sha256(f"vastum-app-encryption:{settings.jwt_secret}".encode()).digest()
    return base64.urlsafe_b64encode(digest).decode()


class Cipher:
    def __init__(self, fernet: MultiFernet):
        self._fernet = fernet

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except (InvalidToken, ValueError) as exc:
            raise DecryptionError("encrypted value cannot be read with the current keys") from exc


def make_cipher(settings: Settings) -> Cipher:
    """New values are encrypted with APP_ENCRYPTION_KEY when set. Decryption also accepts
    the JWT-derived key, so values stored before APP_ENCRYPTION_KEY was configured
    (e.g. queued invite emails) can still be read after it is set."""
    keys = [settings.app_encryption_key] if settings.app_encryption_key else []
    keys.append(_derived_key(settings))
    return Cipher(MultiFernet([Fernet(k) for k in dict.fromkeys(keys)]))


@lru_cache
def _cipher() -> Cipher:
    return make_cipher(get_settings())


def encrypt(plaintext: str) -> str:
    return _cipher().encrypt(plaintext)


def decrypt(ciphertext: str) -> str:
    return _cipher().decrypt(ciphertext)
