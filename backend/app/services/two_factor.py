"""Second step at sign-in: codes from an authenticator app (RFC 6238) and single-use recovery codes."""
import base64
import hashlib
import hmac
import secrets
import time
from datetime import UTC, datetime
from urllib.parse import quote

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decrypt, digest, encrypt
from app.models import RecoveryCode, User

STEP = 30
RECOVERY = 10
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no characters that look alike


def code_at(secret: bytes, step: int, digits: int = 6) -> str:
    mac = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    at = mac[-1] & 0xF
    return str((int.from_bytes(mac[at:at + 4], "big") & 0x7FFFFFFF) % 10**digits).zfill(digits)


def begin(user: User) -> tuple[str, str]:
    """Store a new secret that has no effect until a code proves the app has it. Returns (secret, address for the QR code)."""
    raw = secrets.token_bytes(20)
    user.totp_secret = encrypt(raw)
    text = base64.b32encode(raw).decode()
    return text, f"otpauth://totp/Stratify%20AI:{quote(user.email)}?secret={text}&issuer=Stratify%20AI"


def _accept_code(db: Session, user: User, code: str) -> bool:
    if not user.totp_secret:
        return False
    secret, now = decrypt(user.totp_secret), int(time.time()) // STEP
    for step in (now, now - 1, now + 1):  # clocks differ
        if hmac.compare_digest(code_at(secret, step), code):
            # One UPDATE, so a code that was seen or repeated cannot be used a second time.
            return db.scalar(update(User).where(User.id == user.id, or_(User.totp_last_step.is_(None), User.totp_last_step < step))
                             .values(totp_last_step=step).returning(User.id)) is not None
    return False


def accept(db: Session, user: User, code: str) -> bool:
    """True if the code is valid now, or is an unused recovery code. Either is used up by this."""
    code = code.replace(" ", "").replace("-", "").lower()
    if code.isascii() and code.isdigit() and len(code) == 6:
        return _accept_code(db, user, code)
    return db.scalar(update(RecoveryCode).where(RecoveryCode.user_id == user.id, RecoveryCode.code_hash == digest(code), RecoveryCode.used_at.is_(None))
                     .values(used_at=func.now()).returning(RecoveryCode.id)) is not None


def require(db: Session, user: User, code: str | None) -> None:
    """Called after the password was right."""
    if not user.totp_enabled_at:
        return
    if not code:
        raise AppError(401, "two_factor_required", "Enter the code from your authenticator app.")
    if not accept(db, user, code):
        raise AppError(401, "two_factor_invalid", "That code is not right, or was already used. Wait for the next one.", fields={
            "code": "Not right, or already used. Wait for the next one."})


def enable(db: Session, user: User, code: str) -> list[str]:
    if user.totp_enabled_at:
        raise AppError(409, "already_enabled", "Two-factor sign-in is already on.")
    if not _accept_code(db, user, code.replace(" ", "")):
        raise AppError(400, "two_factor_invalid", "That code is not right.", fields={"code": "Not right. Check the clock on your phone, and use the newest code."})
    user.totp_enabled_at = datetime.now(UTC)
    return new_recovery_codes(db, user)


def new_recovery_codes(db: Session, user: User) -> list[str]:
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    codes = ["".join(secrets.choice(ALPHABET) for _ in range(12)) for _ in range(RECOVERY)]
    db.add_all(RecoveryCode(user_id=user.id, code_hash=digest(c)) for c in codes)
    return [f"{c[:4]}-{c[4:8]}-{c[8:]}" for c in codes]


def disable(db: Session, user: User) -> None:
    user.totp_secret = user.totp_enabled_at = user.totp_last_step = None
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))


def codes_left(db: Session, user: User) -> int:
    return db.scalar(select(func.count()).select_from(RecoveryCode).where(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)))
