"""Try an outside service with the settings in .env, and say in plain words what is wrong.

python -m app.check_services email you@example.com   sends one message
python -m app.check_services storage                 writes, reads and deletes one small file
python -m app.check_services ai                      asks whether the key and model exist; sends no document and costs nothing
python -m app.check_services domain                  opens APP_URL as a visitor would

Payments and accounting have their own: tests/live/test_stripe_sandbox.py and app.accounting_check.
"""
import smtplib
import socket
import ssl
import sys
import uuid

import anthropic
import httpx
from botocore.exceptions import BotoCoreError, ClientError

from app.core import storage
from app.core.config import get_settings
from app.services import email


class Wrong(Exception):
    """What is wrong, and what to change."""


def check_email(to: str) -> str:
    s = get_settings()
    if s.email_backend == "console":
        raise Wrong("EMAIL_BACKEND is console, so nothing is sent. Set it to smtp.")
    try:
        email.deliver(to, "Stratify AI test message", "This message shows that email works.\n")
    except smtplib.SMTPAuthenticationError as exc:
        raise Wrong("The mail server refused SMTP_USER or SMTP_PASSWORD.") from exc
    except smtplib.SMTPSenderRefused as exc:
        raise Wrong(f"The mail server refuses to send from {s.email_from}. Verify the domain with the provider, and check EMAIL_FROM.") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        raise Wrong("The mail server refused the recipient. Many providers allow only your own address until the domain is verified.") from exc
    except smtplib.SMTPNotSupportedError as exc:
        raise Wrong("The mail server does not offer STARTTLS or a password here. Use a STARTTLS port, such as 587 or 2587, with SMTP_STARTTLS=true.") from exc
    except (TimeoutError, socket.gaierror, ConnectionError, ssl.SSLError, smtplib.SMTPServerDisconnected) as exc:
        raise Wrong(f"No connection to {s.smtp_host}:{s.smtp_port} ({type(exc).__name__}). Check SMTP_HOST and SMTP_PORT. "
                    "Many hosting companies, DigitalOcean among them, block ports 25, 465 and 587. Use another one your provider offers, such as 2587 (Resend) or 2525.") from exc
    except smtplib.SMTPException as exc:
        raise Wrong(f"The mail server said no: {exc}") from exc
    where = " This is the local mail catcher, not a real provider." if s.smtp_host == "mail" else " Look in the inbox and in spam, and check that SPF, DKIM and DMARC say pass."
    return f"Accepted by {s.smtp_host}.{where}"


def check_storage() -> str:
    s = get_settings()
    key, content = f"check/{uuid.uuid4()}", b"stratify check"
    try:
        storage.put(key, content)
        if storage.backend().read(key) == content:
            raise Wrong("The file was stored without encryption. Do not use this installation.")
        if storage.get(key) != content:
            raise Wrong("The file came back changed.")
        storage.delete(key)
        try:
            storage.backend().read(key)
        except FileNotFoundError:
            pass
        else:
            raise Wrong("The file is still there after deleting it. Check that the key may delete.")
    except ClientError as exc:
        code = exc.response["Error"].get("Code", "")
        hint = {"NoSuchBucket": "S3_BUCKET does not exist in this region or account.", "InvalidAccessKeyId": "AWS_ACCESS_KEY_ID is unknown to this service.",
                "SignatureDoesNotMatch": "AWS_SECRET_ACCESS_KEY is wrong.",
                "AccessDenied": "The key may not do this. It needs reading, writing, deleting and listing in this one bucket.",
                "InvalidArgument": "The service may refuse the encryption header. Set S3_SERVER_SIDE_ENCRYPTION=false.",
                "NotImplemented": "The service may refuse the encryption header. Set S3_SERVER_SIDE_ENCRYPTION=false."}
        raise Wrong(f"{code} while trying {exc.operation_name}. {hint.get(code, 'Check S3_REGION and S3_ENDPOINT_URL.')}") from exc
    except BotoCoreError as exc:
        raise Wrong(f"No answer from the storage service ({type(exc).__name__}). Check S3_ENDPOINT_URL and S3_REGION.") from exc
    return f"Stored encrypted, read back and deleted, in {'bucket ' + str(s.s3_bucket) if s.storage_backend == 's3' else 'the folder on this server (STORAGE_BACKEND=local)'}."


def check_ai() -> str:
    s = get_settings()
    said = []
    if "anthropic" in s.ai_providers:
        if not s.anthropic_api_key:
            raise Wrong("ANTHROPIC_API_KEY is empty. Reading with AI is optional: without it the built-in reader does everything.")
        client = anthropic.Anthropic(api_key=s.anthropic_api_key.get_secret_value(), base_url=s.anthropic_base_url, timeout=20, max_retries=1)
        for model in filter(None, (s.ai_model, s.ai_fallback_model)):
            try:
                said.append(f"{client.models.retrieve(model).id} is available with this key.")
            except anthropic.AuthenticationError as exc:
                raise Wrong("Anthropic does not know this ANTHROPIC_API_KEY.") from exc
            except anthropic.PermissionDeniedError as exc:
                raise Wrong(f"This key may not use {model}.") from exc
            except anthropic.NotFoundError as exc:
                raise Wrong(f"There is no model {model} for this key. Check the spelling of AI_MODEL.") from exc
            except anthropic.APIConnectionError as exc:
                raise Wrong("Anthropic could not be reached from this machine.") from exc
    if "compatible" in s.ai_providers:
        if not s.ai_compatible_url:
            raise Wrong("AI_COMPATIBLE_URL is empty.")
        key = s.ai_compatible_api_key.get_secret_value() if s.ai_compatible_api_key else ""
        try:
            r = httpx.get(s.ai_compatible_url.rstrip("/") + "/models", headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=20)
        except httpx.HTTPError as exc:
            raise Wrong(f"No answer from {s.ai_compatible_url} ({type(exc).__name__}).") from exc
        if r.status_code != 200:
            raise Wrong(f"{s.ai_compatible_url} answered {r.status_code}. Check the address and AI_COMPATIBLE_API_KEY.")
        said.append("The other service answers." + ("" if s.ai_compatible_model and s.ai_compatible_model in r.text else " It does not list AI_COMPATIBLE_MODEL; check the name."))
    if not s.ai_enabled:
        said.append("AI_ENABLED is false, so no document would be sent.")
    return " ".join(said) + " No document was sent and nothing was charged."


def check_domain() -> str:
    url = get_settings().app_url.rstrip("/")
    if not url.startswith("https://"):
        raise Wrong(f"APP_URL is {url}. On a server it must be your https address.")
    try:
        page, state = (httpx.get(url + path, timeout=15, follow_redirects=False) for path in ("/", "/api/v1/status"))
    except httpx.ConnectError as exc:
        text = str(exc).lower()
        raise Wrong("The certificate is not valid yet. Caddy needs ports 80 and 443 open and the A record in place; look at docker compose logs proxy."
                    if "certificate" in text or "ssl" in text else
                    f"{url} cannot be reached. Check the A record (it can take an hour) and that ports 80 and 443 are open.") from exc
    except httpx.HTTPError as exc:
        raise Wrong(f"{url} did not answer properly ({type(exc).__name__}).") from exc
    if page.status_code != 200 or state.status_code != 200:
        raise Wrong(f"The start page answered {page.status_code} and the status address {state.status_code}; both should be 200.")
    if "strict-transport-security" not in page.headers:
        raise Wrong("The certificate works, but the header that keeps browsers on https is missing. Is deploy/compose.prod.yaml in use?")
    return f"{url} opens with a valid certificate, and database, queue and reader all answer."


if __name__ == "__main__":
    checks = {"email": (check_email, 1), "storage": (check_storage, 0), "ai": (check_ai, 0), "domain": (check_domain, 0)}
    what, *rest = sys.argv[1:] or [""]
    if what not in checks or len(rest) != checks[what][1]:
        sys.exit(__doc__)
    try:
        print("Works. " + checks[what][0](*rest))
    except Wrong as problem:
        sys.exit(f"Does not work. {problem}")
