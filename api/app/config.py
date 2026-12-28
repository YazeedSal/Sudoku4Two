from datetime import time
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from py_vapid import Vapid02
from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # A startup error must not print the values: the database URL can hold a password.
    model_config = SettingsConfigDict(env_file="../.env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "postgresql+asyncpg://sudoku@localhost:5433/sudoku4two"

    # The safe value is the default: development conveniences must be asked for.
    app_env: Literal["development", "production"] = "production"
    public_url: str = Field(
        "http://localhost:5173",
        # Render tells a web service its own address.
        validation_alias=AliasChoices("public_url", "render_external_url"),
    )
    """Where people reach the website. Used in the links of emails."""
    allowed_origins: Annotated[list[str], NoDecode] = []
    """Origins that may change state, comma separated. Empty: the origin of public_url."""
    cookie_secure: bool = True
    web_dir: Path | None = None
    """The built website, served by this process. Empty: not served (Vite does in development)."""
    client_ip_header: str = ""
    """A header the host's proxy always overwrites with the visitor's address. Never set it
    without such a proxy: anybody could then claim any address."""

    session_days: int = Field(30, ge=1)
    guest_session_days: int = Field(180, ge=1)
    reset_token_minutes: int = Field(30, ge=1)

    resend_api_key: SecretStr = SecretStr("")
    """Sends password reset emails. Empty: none can be sent (development logs the link)."""
    mail_from: str = ""
    """The sender's address, on a domain that Resend has verified."""
    mail_from_name: str = "Sudoku4Two"

    tournament_daily_time: str = "18:00"
    """UTC time (HH:MM) of the daily public tournament. Empty: none are created."""
    tournament_days_ahead: int = Field(2, ge=0, le=14)
    """How many days before it happens a public tournament is created."""

    vapid_private_key: SecretStr = SecretStr("")
    """Signs Web Push messages (python -m app.push.keys). Empty: notifications are off."""
    vapid_subject: str = ""
    """How a push service can reach you: mailto:... or https://... Empty: public_url."""

    argon2_time_cost: int = Field(3, ge=1)
    argon2_memory_kib: int = Field(65536, ge=8)
    argon2_parallelism: int = Field(4, ge=1)

    @field_validator("database_url")
    @classmethod
    def use_asyncpg(cls, value: str) -> str:
        """Takes the postgresql:// form that hosts give, and libpq's sslmode parameter."""
        parts = urlsplit(value)
        if parts.scheme not in ("postgres", "postgresql", "postgresql+asyncpg"):
            return value
        query = [("ssl" if k == "sslmode" else k, v) for k, v in parse_qsl(parts.query)]
        parts = parts._replace(scheme="postgresql+asyncpg", query=urlencode(query))
        return urlunsplit(parts)

    @field_validator("web_dir", mode="before")
    @classmethod
    def no_web_dir(cls, value: object) -> object:
        return value or None

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("tournament_daily_time")
    @classmethod
    def check_daily_time(cls, value: str) -> str:
        if value:
            time.fromisoformat(value)
            if len(value) != 5:
                raise ValueError("must be HH:MM")
        return value

    @field_validator("vapid_private_key")
    @classmethod
    def check_vapid_key(cls, value: SecretStr) -> SecretStr:
        if value.get_secret_value():
            try:
                Vapid02.from_string(value.get_secret_value())
            except Exception:
                raise ValueError("is not a key made by python -m app.push.keys") from None
        return value

    @field_validator("vapid_subject")
    @classmethod
    def check_vapid_subject(cls, value: str) -> str:
        if value and not value.startswith(("mailto:", "https://")):
            raise ValueError("must start with mailto: or https://")
        return value

    @model_validator(mode="after")
    def check_sender(self) -> Self:
        if self.resend_api_key.get_secret_value() and not self.mail_from:
            raise ValueError("RESEND_API_KEY also needs MAIL_FROM")
        return self

    @model_validator(mode="after")
    def check_cookie(self) -> Self:
        if not self.cookie_secure and self.app_env != "development":
            raise ValueError("COOKIE_SECURE=false is only allowed with APP_ENV=development")
        return self


settings = Settings()
