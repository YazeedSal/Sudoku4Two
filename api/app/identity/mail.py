"""Sending email, through Brevo's transactional API:
https://developers.brevo.com/reference/sendtransacemail

Without BREVO_API_KEY nothing can be sent. Development writes the link to the log instead.
"""

import html
import logging
from typing import Protocol

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
TIMEOUT_SECONDS = 5.0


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


class BrevoMailer:
    """Logs a failure without the address, the link or the key."""

    async def send_password_reset(self, to: str, link: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                response = await _post(client, _reset_email(to, link))
        except Exception as error:
            # Only the kind of error: its message can quote what was sent.
            logger.error("A password reset email was not sent: %s.", type(error).__name__)
            return
        if not response.is_success:
            logger.error("A password reset email was not sent: HTTP %s.", response.status_code)


async def _post(client: httpx.AsyncClient, body: dict) -> httpx.Response:
    headers = {"api-key": settings.brevo_api_key.get_secret_value()}
    try:
        return await client.post(BREVO_URL, json=body, headers=headers)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        # Nothing was sent, so trying once more cannot send it twice.
        return await client.post(BREVO_URL, json=body, headers=headers)


def _reset_email(to: str, link: str) -> dict:
    intro = "Somebody, hopefully you, asked to choose a new password for your Sudoku4Two account."
    once = f"The link works once, for {settings.reset_token_minutes} minutes."
    ignore = "If you did not ask for this, you can ignore this email. Your password is unchanged."
    # The link is not an <a> tag: Brevo's click tracking rewrites those, and it cannot be
    # switched off for one message. Mail programs make a plain address clickable.
    return {
        "sender": {"email": settings.mail_from, "name": settings.mail_from_name},
        "to": [{"email": to}],
        "subject": "Choose a new password for Sudoku4Two",
        "textContent": f"{intro}\n\n{link}\n\n{once}\n\n{ignore}\n",
        "htmlContent": (
            f"<!doctype html><html><body><p>{intro}</p><p>Open this address:</p>"
            f"<p>{html.escape(link)}</p><p>{once}</p><p>{ignore}</p></body></html>"
        ),
    }


def get_mailer() -> Mailer | None:
    """None: this server cannot send email."""
    if settings.app_env == "development":
        return LogMailer()
    return BrevoMailer() if settings.brevo_api_key.get_secret_value() else None
