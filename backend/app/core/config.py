import ssl
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore", hide_input_in_errors=True)

    app_env: Literal["development", "test", "production"] = "development"

    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "securefdr"
    db_user: str = "securefdr"
    db_password: SecretStr = SecretStr("")
    # A hosted database gives one address with everything in it. It replaces the DB_ values and always uses TLS.
    hosted_database: SecretStr = Field(SecretStr(""), validation_alias="DATABASE_URL")

    jwt_secret: SecretStr
    audit_hmac_key: SecretStr
    mfa_key: SecretStr

    access_token_minutes: int = 15
    reset_link_minutes: int = 30
    cookie_secure: bool = True

    cors_origins: list[str] = ["http://localhost:5173"]
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]

    rate_limit_global: int = 300
    rate_limit_login: int = 10
    rate_limit_refresh: int = 30
    rate_limit_reset: int = 5
    rate_limit_upload: int = 20
    max_body_bytes: int = 1024 * 1024
    max_upload_bytes: int = 10 * 1024 * 1024
    # "database" is for hosts that lose their files at every restart.
    document_storage: Literal["disk", "database"] = "disk"
    storage_dir: Path = REPO_ROOT / "storage"

    # Name of the header in which the host's own proxy puts the visitor's address. Set it only when that proxy
    # always overwrites the header and nothing can reach the API around it; otherwise addresses can be forged.
    client_ip_header: str = ""
    website_dir: Path | None = None  # the built website, when the API also serves it
    demo_mode: bool = False  # a public copy with invented data; allows the demo accounts in production
    password_slots: int = Field(4, ge=1)  # hashes at the same time, 64 MiB each

    tesseract_path: str = ""  # empty: look in the usual places
    read_timeout_seconds: int = 25

    # Email is off while smtp_host is empty. The connection always uses STARTTLS.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "securefdr@example.com"

    seed_password: SecretStr | None = None

    @model_validator(mode="after")
    def _check_security(self) -> "Settings":
        if not self.db_password.get_secret_value() and not self.hosted_database.get_secret_value():
            raise ValueError("Set DB_PASSWORD or DATABASE_URL")
        keys = [k.get_secret_value() for k in (self.jwt_secret, self.audit_hmac_key, self.mfa_key)]
        if min(map(len, keys)) < 32:
            raise ValueError("JWT_SECRET, AUDIT_HMAC_KEY and MFA_KEY must each be at least 32 characters")
        if len(set(keys)) < 3:
            raise ValueError("JWT_SECRET, AUDIT_HMAC_KEY and MFA_KEY must differ")
        if self.app_env == "production":
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if "*" in self.cors_origins or "*" in self.allowed_hosts:
                raise ValueError("Wildcard origins or hosts are not allowed in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def database_url(self) -> URL:
        if hosted := self.hosted_database.get_secret_value().strip():
            # Options such as sslmode are for other drivers. database_options() asks for more than they do.
            return make_url(hosted).set(drivername="postgresql+pg8000", query={})
        return URL.create(
            "postgresql+pg8000", self.db_user, self.db_password.get_secret_value(),
            self.db_host, self.db_port, self.db_name,
        )

    @property
    def database_options(self) -> dict:
        """A hosted database is reached over the internet: encrypted, with its certificate and name checked."""
        hosted = self.hosted_database.get_secret_value().strip()
        return {"timeout": 30} | ({"ssl_context": ssl.create_default_context()} if hosted else {})


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
