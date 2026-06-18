"""Symmetric encryption for child-bot tokens at rest (Fernet).

If no ENCRYPTION_KEY is configured we generate an ephemeral in-memory key so the
app still runs for a demo — but tokens encrypted with it won't be decryptable
after a restart. Production must set ENCRYPTION_KEY.
"""
from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from .config import settings


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = settings.encryption_key
    if not key:
        # Ephemeral key — fine for a single-process demo.
        key = Fernet.generate_key().decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_token(plaintext: str) -> str:
    """Encrypt a bot token -> storable string."""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a stored token string. Raises InvalidToken on tamper/wrong key."""
    return _fernet().decrypt(ciphertext.encode()).decode()


def can_decrypt(ciphertext: str) -> bool:
    """True if the ciphertext decrypts with the current key (no exception)."""
    try:
        decrypt_token(ciphertext)
        return True
    except (InvalidToken, Exception):
        return False
