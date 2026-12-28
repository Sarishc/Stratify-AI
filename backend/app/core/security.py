"""Password hashing, opaque tokens and encryption at rest."""
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, MultiFernet

from app.core.config import get_settings

_hasher = PasswordHasher()
# Verified when the account does not exist, so response time does not reveal who has one.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token(prefix: str = "") -> tuple[str, str]:
    """Return (token to hand out, digest to store). The token itself is never stored."""
    token = prefix + secrets.token_urlsafe(32)
    return token, digest(token)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def cipher() -> MultiFernet:
    s = get_settings()
    return MultiFernet([Fernet(k.encode()) for k in [s.encryption_key.get_secret_value(), *s.retired_keys]])


def encrypt(data: bytes) -> bytes:
    return cipher().encrypt(data)


def decrypt(data: bytes) -> bytes:
    return cipher().decrypt(data)
