"""Request and response bodies of the identity endpoints (guests and accounts)."""

import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StrictBool

from app.contract.common import ContractModel, Id, UtcDatetime

PASSWORD_MIN = 8
PASSWORD_MAX = 128


def _encodable(value: str) -> str:
    # JSON allows half of a surrogate pair, which cannot be stored or hashed.
    if any(unicodedata.category(char) == "Cs" for char in value):
        raise ValueError("contains characters that are not allowed")
    return value


def _printable(value: str) -> str:
    # Control, format (such as text direction overrides) and unassigned characters.
    if any(unicodedata.category(char).startswith("C") for char in value):
        raise ValueError("contains characters that are not allowed")
    if value != value.strip():
        raise ValueError("must not start or end with a space")
    return value


type Username = Annotated[
    str,
    Field(
        strict=True,
        min_length=3,
        max_length=20,
        pattern=r"^[A-Za-z0-9_]{3,20}$",
        description="Letters, digits and underscore. Unique ignoring case.",
    ),
]
type Email = Annotated[
    str,
    Field(
        strict=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        description="Unique ignoring case.",
    ),
    AfterValidator(_printable),
]
type NewPassword = Annotated[
    str,
    Field(strict=True, min_length=PASSWORD_MIN, max_length=PASSWORD_MAX),
    AfterValidator(_encodable),
]
type GivenPassword = Annotated[
    str,
    Field(strict=True, min_length=1, max_length=PASSWORD_MAX, description="An existing password."),
    AfterValidator(_encodable),
]
type DisplayName = Annotated[
    str, Field(strict=True, min_length=1, max_length=30), AfterValidator(_printable)
]


class Me(ContractModel):
    """The signed-in user, as told to that user only."""

    user_id: Id
    is_guest: StrictBool
    display_name: str
    username: str | None
    """Null for a guest."""
    email: str | None
    """Null for a guest."""
    created_at: UtcDatetime


class Done(ContractModel):
    ok: Literal[True]


class SignUpRequest(ContractModel):
    username: Username
    email: Email
    password: NewPassword


class SignInRequest(ContractModel):
    identifier: Annotated[
        str, Field(strict=True, min_length=1, max_length=254), AfterValidator(_printable)
    ]
    """Email or username."""
    password: GivenPassword


class ChangeDisplayNameRequest(ContractModel):
    new_display_name: DisplayName


class ChangePasswordRequest(ContractModel):
    current_password: GivenPassword
    new_password: NewPassword


class PasswordResetRequest(ContractModel):
    email: Email


class ResetPasswordRequest(ContractModel):
    token: Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{20,128}$")]
    """From the link in the reset email."""
    new_password: NewPassword


class DeleteAccountRequest(ContractModel):
    password: GivenPassword | None
    """Null for a guest. An account must give its password."""
