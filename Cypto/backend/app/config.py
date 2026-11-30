from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    environment: str = "development"
    secret_key: str
    database_url: str
    public_origin: str = "http://localhost:5173"

    cookie_secure: bool | None = None
    session_ttl_hours: int = 168
    rate_limit_enabled: bool = True
    trust_proxy: bool = False

    node_bin: str = "node"
    zk_worker_path: Path = ROOT_DIR / "zk" / "worker.mjs"
    verification_key_path: Path = ROOT_DIR / "build" / "verification_key.json"
    migrations_dir: Path = ROOT_DIR / "database" / "migrations"
    frontend_dist: Path = ROOT_DIR / "frontend" / "dist"

    challenge_ttl_seconds: int = 600

    # Merchant verification checks (one per student interaction)
    check_ttl_seconds: int = 600
    check_max_ttl_seconds: int = 3600
    max_open_checks_per_merchant: int = 200
    # The simulated shop calls the merchant API on the shop's behalf. A real merchant
    # does that from its own server, so the demo endpoint is off in production by default.
    demo_shop_enabled: bool | None = None

    # Claim invitations and email verification
    invitation_ttl_days: int = 14
    email_verification_ttl_hours: int = 24
    bulk_max_rows: int = 200
    bulk_max_bytes: int = 256 * 1024

    # Outgoing email: console (development), smtp, or memory (tests only)
    mail_backend: str = "console"
    mail_from: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    smtp_timeout_seconds: int = 10
    dev_outbox_dir: Path = ROOT_DIR / ".dev-outbox"

    @field_validator("environment")
    @classmethod
    def _known_environment(cls, value: str) -> str:
        if value not in {"development", "production", "test"}:
            raise ValueError("ENVIRONMENT must be development, production or test")
        return value

    @field_validator("mail_backend")
    @classmethod
    def _known_mail_backend(cls, value: str) -> str:
        if value not in {"console", "smtp", "memory"}:
            raise ValueError("MAIL_BACKEND must be console, smtp or memory")
        return value

    @field_validator(
        "invitation_ttl_days",
        "email_verification_ttl_hours",
        "check_ttl_seconds",
        "check_max_ttl_seconds",
        "max_open_checks_per_merchant",
    )
    @classmethod
    def _positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("expiry settings must be at least 1")
        return value

    @field_validator("secret_key")
    @classmethod
    def _strong_secret(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")
        return value

    @field_validator("public_origin")
    @classmethod
    def _strip_origin(cls, value: str) -> str:
        return value.rstrip("/")

    @model_validator(mode="after")
    def _defaults(self) -> "Settings":
        if self.cookie_secure is None:
            self.cookie_secure = self.environment == "production"
        if self.demo_shop_enabled is None:
            self.demo_shop_enabled = self.environment != "production"
        if self.environment == "production" and self.mail_backend != "smtp":
            raise ValueError("MAIL_BACKEND must be smtp in production")
        if self.mail_backend == "memory" and self.environment != "test":
            raise ValueError("MAIL_BACKEND=memory is only allowed when ENVIRONMENT=test")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
