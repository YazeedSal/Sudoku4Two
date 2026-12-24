"""Sending email. There is no provider yet.

To go live: write a Mailer that calls the provider, return it from get_mailer,
and set PUBLIC_URL to the website's address.
"""

import logging
from typing import Protocol

from app.config import settings

logger = logging.getLogger(__name__)


class Mailer(Protocol):
    async def send_password_reset(self, to: str, link: str) -> None: ...


class LogMailer:
    """Writes the reset link, which gives access to the account, to the server log."""

    def __init__(self) -> None:
        if settings.app_env != "development":
            raise RuntimeError("LogMailer is only for APP_ENV=development")

    async def send_password_reset(self, to: str, link: str) -> None:
        # A warning, so that it shows without any logging setup.
        logger.warning("Development mail to %s: reset your password at %s", to, link)


class NoMailer:
    async def send_password_reset(self, to: str, link: str) -> None:
        logger.error("No email provider is configured: a password reset email was not sent.")


def get_mailer() -> Mailer:
    return LogMailer() if settings.app_env == "development" else NoMailer()
