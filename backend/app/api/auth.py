"""Registration, verification, sessions, password recovery and the user's own account."""
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.api.deps import COOKIE, CurrentUser, Db, client_ip, current_session
from app.core.config import get_settings
from app.core.db import tenant_session
from app.core.errors import AppError
from app.core.redis import rate_limit
from app.core.security import digest, hash_password, new_token, verify_password
from app.models import AuthToken, Invitation, Membership, Organization, User, UserSession
from app.services import audit, email, organizations, two_factor
from app.workers.queue import send_email

router = APIRouter(prefix="/auth", tags=["Account"])
COMMON = {"password", "stratify", "qwerty", "letmein", "welcome", "123456"}


def _email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[^@\s\x00-\x1f]{1,64}@[a-z0-9.-]+\.[a-z0-9-]{2,}", value):
        raise ValueError("Enter a valid email address")
    return value


def _password(value: str) -> str:
    if any(value.lower().startswith(c) for c in COMMON) or len(set(value)) < 5:
        raise ValueError("Choose a less predictable password")
    return value


Email = Annotated[str, StringConstraints(max_length=254), AfterValidator(_email)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128), AfterValidator(_password)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120,
                                        pattern=r"^[^\r\n<>]+$")]


class Message(BaseModel):
    message: str


class RegisterIn(BaseModel):
    email: Email
    password: Password
    full_name: Name
    invite_token: str | None = Field(None, max_length=200)


class LoginIn(BaseModel):
    email: Email
    password: str = Field(max_length=128)
    code: str | None = Field(None, max_length=40)  # from the authenticator app, or a recovery code


class EmailIn(BaseModel):
    email: Email


class TokenIn(BaseModel):
    token: str = Field(max_length=200)


class VerifyIn(TokenIn):
    password: str = Field(max_length=128)


class ResetIn(TokenIn):
    password: Password


class OrgSummary(BaseModel):
    id: uuid.UUID
    name: str
    role: Literal["owner", "admin", "reviewer", "viewer"]


class Me(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    two_factor: bool
    organizations: list[OrgSummary]


class ProfileIn(BaseModel):
    full_name: Name


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: Password


class ConfirmIn(BaseModel):
    password: str = Field(max_length=128)
    code: str | None = Field(None, max_length=40)


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=40)


class TwoFactorSetup(BaseModel):
    secret: str
    address: str


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


def _issue(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    # A new link retires the old ones.
    db.execute(update(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose,
                                       AuthToken.used_at.is_(None)).values(used_at=func.now()))
    token, hashed = new_token()
    db.add(AuthToken(user_id=user.id, purpose=purpose, token_hash=hashed, expires_at=datetime.now(UTC) + ttl))
    return token


def _redeem(db: Session, token: str, purpose: str) -> User:
    # One UPDATE, so two simultaneous requests cannot both use the token.
    user_id = db.scalar(update(AuthToken).where(
        AuthToken.token_hash == digest(token), AuthToken.purpose == purpose, AuthToken.used_at.is_(None),
        AuthToken.expires_at > func.now()).values(used_at=func.now()).returning(AuthToken.user_id))
    if user_id is None:
        raise AppError(400, "invalid_token", "This link has expired or was already used. Request a new one.")
    return db.get_one(User, user_id)


def start_session(db: Session, response: Response, user: User) -> None:
    s = get_settings()
    token, hashed = new_token()
    db.add(UserSession(user_id=user.id, token_hash=hashed,
                       expires_at=datetime.now(UTC) + timedelta(days=s.session_days)))
    response.set_cookie(COOKIE, token, max_age=s.session_days * 86400, httponly=True, samesite="lax",
                        secure=s.app_url.startswith("https://"), path="/")


def me(db: Session, user: User) -> Me:
    rows = db.scalars(select(Membership).join(Organization).where(Membership.user_id == user.id)
                      .order_by(Organization.name))
    return Me(id=user.id, email=user.email, full_name=user.full_name, two_factor=user.totp_enabled_at is not None,
              organizations=[OrgSummary(id=m.org_id, name=m.organization.name, role=m.role) for m in rows])


@router.post("/register", status_code=202)
def register(body: RegisterIn, request: Request, response: Response, db: Db) -> Message:
    """Start an account. The answer is the same whether or not the address is already registered."""
    rate_limit("register", client_ip(request), 10, 3600)
    hashed = hash_password(body.password)
    existing = db.scalar(select(User).where(User.email == body.email))

    if body.invite_token:
        # Holding the emailed token proves control of the address, so no second email is needed.
        invite = organizations.find_invitation(db, body.invite_token)
        if invite.email != body.email:
            raise AppError(400, "invite_mismatch", "This invitation was sent to a different email address.")
        if existing:
            raise AppError(409, "account_exists", "You already have an account. Sign in to accept the invitation.")
        user = User(email=body.email, full_name=body.full_name, password_hash=hashed,
                    email_verified_at=datetime.now(UTC))
        db.add(user)
        db.flush()
        organizations.accept_invitation(db, invite, user)
        start_session(db, response, user)
        db.commit()
        return Message(message="joined")

    if existing and existing.email_verified_at:
        send_email(body.email, *email.already_registered())
    else:
        if existing:
            # Never confirmed: whoever confirms the address now sets the password.
            existing.full_name, existing.password_hash = body.full_name, hashed
            user = existing
        else:
            user = User(email=body.email, full_name=body.full_name, password_hash=hashed)
            db.add(user)
            db.flush()
        token = _issue(db, user, "verify", timedelta(hours=24))
        db.commit()
        send_email(body.email, *email.verification(token))
    return Message(message="Check your email for a confirmation link.")


@router.post("/verify-email")
def verify_email(body: VerifyIn, request: Request, response: Response, db: Db) -> Me:
    """Confirm an address and sign in.

    The password is required because someone else may have registered this address: without it,
    clicking their link would activate an account whose password they know.
    """
    rate_limit("token", client_ip(request), 30, 600)
    user = _redeem(db, body.token, "verify")
    if not verify_password(body.password, user.password_hash):
        db.rollback()  # the link stays usable
        raise AppError(400, "invalid_credentials", "That is not the password this account was registered with.")
    user.email_verified_at = datetime.now(UTC)
    start_session(db, response, user)
    db.commit()
    return me(db, user)


@router.post("/resend-verification", status_code=202)
def resend_verification(body: EmailIn, request: Request, db: Db) -> Message:
    rate_limit("resend_ip", client_ip(request), 10, 3600)
    rate_limit("resend", digest(body.email), 3, 3600)
    user = db.scalar(select(User).where(User.email == body.email))
    if user and not user.email_verified_at:
        token = _issue(db, user, "verify", timedelta(hours=24))
        db.commit()
        send_email(user.email, *email.verification(token))
    return Message(message="If that address needs confirming, a new link is on its way.")


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Db) -> Me:
    rate_limit("login_ip", client_ip(request), 30, 600)
    rate_limit("login", digest(body.email), 10, 600)
    user = db.scalar(select(User).where(User.email == body.email))
    if not verify_password(body.password, user.password_hash if user else None):
        raise AppError(401, "invalid_credentials", "The email or password is incorrect.")
    if not user.email_verified_at:
        raise AppError(403, "email_unverified", "Confirm your email address first. We can send a new link.")
    two_factor.require(db, user, body.code)
    start_session(db, response, user)
    db.commit()
    return me(db, user)


@router.post("/logout", status_code=204)
def logout(session: Annotated[UserSession, Depends(current_session)], response: Response, db: Db) -> None:
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE, path="/")


@router.post("/forgot-password", status_code=202)
def forgot_password(body: EmailIn, request: Request, db: Db) -> Message:
    rate_limit("forgot_ip", client_ip(request), 10, 3600)
    rate_limit("forgot", digest(body.email), 3, 3600)
    user = db.scalar(select(User).where(User.email == body.email))
    if user:
        token = _issue(db, user, "reset", timedelta(hours=1))
        db.commit()
        send_email(user.email, *email.password_reset(token))
    return Message(message="If that address has an account, a reset link is on its way.")


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request, db: Db) -> Message:
    rate_limit("token", client_ip(request), 30, 600)
    user = _redeem(db, body.token, "reset")
    user.password_hash = hash_password(body.password)  # signing in afterwards still needs the second step
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()
    send_email(user.email, *email.security_change("Your password was changed"))
    return Message(message="Password changed. Sign in with the new one.")


@router.get("/me")
def get_me(user: CurrentUser, db: Db) -> Me:
    return me(db, user)


@router.patch("/me")
def update_me(body: ProfileIn, user: CurrentUser, db: Db) -> Me:
    user.full_name = body.full_name
    db.commit()
    return me(db, user)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, user: CurrentUser, db: Db,
                    session: Annotated[UserSession, Depends(current_session)]) -> None:
    rate_limit("password", str(user.id), 10, 600)
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(400, "invalid_credentials", "The current password is incorrect.")
    user.password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != session.id))
    db.commit()
    send_email(user.email, *email.security_change("Your password was changed"))


def _confirm(db: Session, user: User, body: ConfirmIn) -> None:
    rate_limit("password", str(user.id), 10, 600)
    if not verify_password(body.password, user.password_hash):
        raise AppError(400, "invalid_credentials", "The password is incorrect.", fields={"password": "The password is incorrect."})
    two_factor.require(db, user, body.code)


@router.post("/two-factor/setup")
def two_factor_setup(body: ConfirmIn, user: CurrentUser, db: Db) -> TwoFactorSetup:
    """Start: get a secret for the authenticator app. Nothing changes until `enable`."""
    if user.totp_enabled_at:
        raise AppError(409, "already_enabled", "Two-factor sign-in is already on.")
    _confirm(db, user, body)
    secret, address = two_factor.begin(user)
    db.commit()
    return TwoFactorSetup(secret=secret, address=address)


@router.post("/two-factor/enable")
def two_factor_enable(body: CodeIn, user: CurrentUser, db: Db, session: Annotated[UserSession, Depends(current_session)]) -> RecoveryCodes:
    """Finish with a code from the app. Every other session ends. The recovery codes are shown only here."""
    rate_limit("password", str(user.id), 10, 600)
    codes = two_factor.enable(db, user, body.code)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != session.id))
    db.commit()
    send_email(user.email, *email.security_change("Two-factor sign-in was turned on"))
    return RecoveryCodes(recovery_codes=codes)


@router.post("/two-factor/recovery-codes")
def two_factor_recovery_codes(body: ConfirmIn, user: CurrentUser, db: Db) -> RecoveryCodes:
    """Replace the recovery codes."""
    if not user.totp_enabled_at:
        raise AppError(409, "not_enabled", "Two-factor sign-in is off.")
    _confirm(db, user, body)
    codes = two_factor.new_recovery_codes(db, user)
    db.commit()
    return RecoveryCodes(recovery_codes=codes)


@router.post("/two-factor/disable", status_code=204)
def two_factor_disable(body: ConfirmIn, user: CurrentUser, db: Db) -> None:
    if not user.totp_enabled_at:
        raise AppError(409, "not_enabled", "Two-factor sign-in is off.")
    _confirm(db, user, body)
    two_factor.disable(db, user)
    db.commit()
    send_email(user.email, *email.security_change("Two-factor sign-in was turned off"))


@router.post("/delete-account", status_code=204)
def delete_account(body: ConfirmIn, user: CurrentUser, response: Response, db: Db) -> None:
    """Delete the user, and any organization in which they are the only member."""
    rate_limit("password", str(user.id), 10, 600)
    if not verify_password(body.password, user.password_hash):
        raise AppError(400, "invalid_credentials", "The password is incorrect.")
    two_factor.require(db, user, body.code)
    solo: list[Organization] = []
    for m in db.scalars(select(Membership).where(Membership.user_id == user.id)).all():
        members = db.scalar(select(func.count()).select_from(Membership).where(Membership.org_id == m.org_id))
        if members == 1:
            organizations.check_deletable(m.organization)
            solo.append(m.organization)
        elif m.role == "owner" and organizations.owner_count(db, m.org_id) == 1:
            raise AppError(409, "sole_owner",
                           f"You are the only owner of {m.organization.name}. Make someone else an owner first.")
        else:
            with tenant_session(m.org_id) as tenant_db:
                audit.record(tenant_db, m.org_id, "member.left", actor_id=user.id, actor_label=user.full_name)
                tenant_db.commit()
    db.execute(delete(Invitation).where(Invitation.email == user.email))
    user_id = user.id
    db.commit()
    for org in solo:
        organizations.delete_organization(org.id)
    db.execute(delete(User).where(User.id == user_id))
    db.commit()
    response.delete_cookie(COOKIE, path="/")
