"""Symmetric encryption for secrets at rest (Fernet: AES-128-CBC + HMAC)."""
import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.app_encryption_key
    if not key:
        # Development fallback: a stable key derived from JWT_SECRET.
        digest = hashlib.sha256(f"vastum-app-encryption:{settings.jwt_secret}".encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key)


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    return _fernet().decrypt(ciphertext.encode()).decode()
