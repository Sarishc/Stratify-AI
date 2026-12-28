"""Transactional email. Failures are logged and retried by the worker, never swallowed."""
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings


def deliver(to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.email_from, to, subject
    msg.set_content(body)
    if s.email_backend == "console":
        print(f"\n--- email (console backend, development only) ---\n{msg}\n---", flush=True)
        return
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user and s.smtp_password:
            smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
        smtp.send_message(msg)


def _link(path: str) -> str:
    return get_settings().app_url.rstrip("/") + path


# Tokens go in the URL fragment: browsers never send it to a server, so it stays out of access logs.
def verification(token: str) -> tuple[str, str]:
    return "Confirm your email for Stratify AI", (
        f"Welcome to Stratify AI.\n\nConfirm your email address to finish signing up:\n"
        f"{_link('/verify-email#token=' + token)}\n\nThe link works for 24 hours. "
        "If you did not sign up, ignore this message.\n")


def already_registered() -> tuple[str, str]:
    return "You already have a Stratify AI account", (
        f"Someone tried to sign up with this address, which already has an account.\n\n"
        f"Sign in: {_link('/login')}\nForgot your password? {_link('/forgot-password')}\n\n"
        "If this was not you, no action is needed.\n")


def password_reset(token: str) -> tuple[str, str]:
    return "Reset your Stratify AI password", (
        f"Choose a new password:\n{_link('/reset-password#token=' + token)}\n\n"
        "The link works once, for one hour. If you did not ask for it, ignore this message.\n")


def invitation(token: str, org_name: str, role: str) -> tuple[str, str]:
    org_name = " ".join(org_name.split())
    return f"Join {org_name} on Stratify AI", (
        f"You have been invited to join {org_name} as {role}.\n\n"
        f"Accept: {_link('/invite#token=' + token)}\n\nThe invitation expires in 7 days.\n")


def contact_request(name: str, address: str, company: str | None, message: str) -> tuple[str, str]:
    return "New message from the contact form", (
        f"Name: {name}\nEmail: {address}\nCompany: {company or 'not given'}\n\n{message}\n\n"
        "Written by a visitor to the website. Do not trust links in it.\n")


def security_change(what: str) -> tuple[str, str]:
    return f"{what} for Stratify AI", (
        f"{what}.\n\nIf this was you, there is nothing to do. If not, reset your password now: {_link('/forgot-password')}\n")
