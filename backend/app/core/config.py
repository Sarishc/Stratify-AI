"""Application settings, validated once at start-up.

Unsafe values are a start-up failure outside development, never a silent default.
"""
import hashlib
from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# SHA-256 of the encryption key that was published in this repository's history. Anyone can read it there.
LEAKED_KEYS = {"f7f3384407cc3220bad9dab2e883b4d03578ed1acd0c2c480d5984a4f29a4912"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True,
                                      hide_input_in_errors=True)

    environment: Literal["development", "test", "staging", "production"] = "development"
    # The API and worker connect as a role that cannot bypass row-level security.
    database_url: str
    # The owner role, used only by migrations and backups.
    migration_database_url: str | None = None
    app_db_role: str = "stratify_app"
    db_pool_size: int = 10
    redis_url: str
    app_url: str = "http://localhost:3000"

    # Fernet key: encrypts stored documents and webhook signing secrets.
    encryption_key: SecretStr
    # Retired keys, comma separated. They still decrypt, which is what makes rotation possible.
    encryption_keys_retired: SecretStr = SecretStr("")

    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: str = "./data/documents"
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    # Files are encrypted by us first; this asks the service to do it once more. Some services refuse the request header.
    s3_server_side_encryption: bool = True

    max_upload_mb: int = Field(20, ge=1, le=100)
    max_pages: int = Field(50, ge=1, le=500)
    # Processor cores one worker process may use to read a scan.
    ocr_threads: int = Field(2, ge=1, le=16)
    session_days: int = 14
    session_idle_hours: int = 24

    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    email_from: str = "Stratify AI <no-reply@localhost>"
    contact_email: str | None = None  # told about messages from the contact form
    alert_email: str | None = None  # told when something on the installation needs attention

    # External AI is off unless the operator enables it here AND an organization opts in.
    ai_enabled: bool = False
    # Tried in this order; the next one is asked only when the one before it gave no usable answer.
    ai_providers: Annotated[list[Literal["anthropic", "compatible"]], NoDecode] = ["anthropic"]
    # Per organization and calendar month. Once spent, documents are read by the built-in reader alone.
    # An organization can set a lower limit for itself, never a higher one.
    ai_monthly_limit_usd: float = Field(20, gt=0)
    # "unsure" asks only about documents the built-in reader would send to a person. "always" asks about every document.
    ai_when: Literal["unsure", "always"] = "unsure"
    anthropic_api_key: SecretStr | None = None
    anthropic_base_url: str | None = None
    ai_model: str = "claude-opus-5-6"
    # Another Claude model that may answer when ai_model declines a request. Leave blank and nothing else is ever asked.
    # Customers see its name before they agree, and changing it asks them again.
    ai_fallback_model: str | None = None
    # USD per million tokens. Used for cost tracking; update along with ai_model.
    ai_input_usd_per_mtok: float = 4.0
    ai_output_usd_per_mtok: float = 20.0
    # Any service with an OpenAI-style /chat/completions endpoint, or a model on your own machine.
    ai_compatible_url: str | None = None
    ai_compatible_api_key: SecretStr | None = None
    ai_compatible_model: str | None = None
    # Shown to customers before they agree. Say who receives the text and how long it is kept.
    ai_compatible_name: str | None = None
    ai_compatible_note: str = "It keeps requests as set out in its own terms."
    ai_compatible_input_usd_per_mtok: float = 0.0
    ai_compatible_output_usd_per_mtok: float = 0.0

    # Customers connect their own accounts through the operator's registered apps. Leave blank to hide one.
    quickbooks_client_id: str | None = None
    quickbooks_client_secret: SecretStr | None = None
    quickbooks_sandbox: bool = True
    xero_client_id: str | None = None
    xero_client_secret: SecretStr | None = None
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None

    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None
    stripe_allow_live: bool = False
    stripe_api_url: str | None = None  # only for tests against Stripe's own mock server
    stripe_portal_configuration: str | None = None
    stripe_price_starter_monthly: str | None = None
    stripe_price_starter_annual: str | None = None
    stripe_price_growth_monthly: str | None = None
    stripe_price_growth_annual: str | None = None
    stripe_price_business_monthly: str | None = None
    stripe_price_business_annual: str | None = None

    rate_limit_enabled: bool = True
    # Set only when a proxy you control overwrites X-Forwarded-For.
    trust_proxy: bool = False
    # Lets webhooks reach private addresses. For local testing only.
    webhook_allow_private: bool = False
    metrics_token: SecretStr | None = None

    @property
    def deployed(self) -> bool:
        return self.environment in ("staging", "production")

    @field_validator("ai_providers", mode="before")
    @classmethod
    def _split(cls, value):
        return [v.strip() for v in value.split(",") if v.strip()] if isinstance(value, str) else value

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if hashlib.sha256(self.encryption_key.get_secret_value().encode()).hexdigest() in LEAKED_KEYS:
            raise ValueError("ENCRYPTION_KEY was published in Git history. Make a new one, and list this one in "
                             "ENCRYPTION_KEYS_RETIRED until `python -m app.admin reencrypt` has run")
        for key in [self.encryption_key.get_secret_value(), *self.retired_keys]:
            try:
                Fernet(key.encode())
            except ValueError as exc:
                raise ValueError("encryption keys must be valid Fernet keys (see .env.example)") from exc
        if self.storage_backend == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        if self.email_backend == "smtp" and not self.smtp_host:
            raise ValueError("SMTP_HOST is required when EMAIL_BACKEND=smtp")
        if self.ai_enabled:
            if not self.ai_providers:
                raise ValueError("AI_PROVIDERS must name at least one provider when AI_ENABLED=true")
            if "anthropic" in self.ai_providers and not self.anthropic_api_key:
                raise ValueError("ANTHROPIC_API_KEY is required when AI_PROVIDERS includes anthropic")
            if "compatible" in self.ai_providers:
                if not (self.ai_compatible_url and self.ai_compatible_model and self.ai_compatible_name):
                    raise ValueError("AI_COMPATIBLE_URL, AI_COMPATIBLE_MODEL and AI_COMPATIBLE_NAME are required when "
                                     "AI_PROVIDERS includes compatible")
                parts = urlsplit(self.ai_compatible_url)
                # Without encryption, only this machine or a neighbouring container (a name without dots).
                if parts.scheme != "https" and not (parts.scheme == "http" and (parts.hostname == "127.0.0.1" or "." not in (parts.hostname or "."))):
                    raise ValueError("AI_COMPATIBLE_URL must be https, or http to this machine or a container beside it")
        for name in ("quickbooks", "xero", "google"):
            if bool(getattr(self, f"{name}_client_id")) != bool(getattr(self, f"{name}_client_secret")):
                raise ValueError(f"{name.upper()}_CLIENT_ID and {name.upper()}_CLIENT_SECRET go together")
        if self.stripe_secret_key:
            live = "_live_" in self.stripe_secret_key.get_secret_value()
            if live and not self.stripe_allow_live:
                raise ValueError("Live Stripe key refused: set STRIPE_ALLOW_LIVE=true only once live billing is approved")
            if not self.stripe_webhook_secret:
                raise ValueError("STRIPE_WEBHOOK_SECRET is required with STRIPE_SECRET_KEY")
        if self.deployed:
            if not self.app_url.startswith("https://"):
                raise ValueError("APP_URL must be https outside development")
            if self.email_backend == "console":
                raise ValueError("EMAIL_BACKEND=console writes sign-in links to logs; use smtp when deployed")
            if not self.alert_email:
                raise ValueError("ALERT_EMAIL is required when deployed: somebody has to hear when something breaks")
            if self.webhook_allow_private or not self.rate_limit_enabled:
                raise ValueError("WEBHOOK_ALLOW_PRIVATE and disabled rate limits are for local use only")
        return self

    @property
    def retired_keys(self) -> list[str]:
        return [k.strip() for k in self.encryption_keys_retired.get_secret_value().split(",") if k.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
