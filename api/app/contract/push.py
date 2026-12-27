"""Notifications: what a player wants to hear about, and where their browser can be reached."""

from typing import Annotated

from pydantic import Field, StrictBool

from app.contract.common import ContractModel, Id, UtcDatetime

type PushEndpoint = Annotated[
    str,
    Field(strict=True, min_length=12, max_length=1000, description="The push service's address."),
]
type PushKey = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{87}=?$")]
"""The browser's public key: 65 bytes in base64url."""
type PushSecret = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9_-]{22}(==)?$")]
"""The browser's secret: 16 bytes in base64url."""


class NotificationSettings(ContractModel):
    """One choice per kind of notification, for all of the account's devices."""

    invites: StrictBool
    tournaments: StrictBool


class PushKeys(ContractModel):
    p256dh: PushKey
    auth: PushSecret


class PushSubscriptionInfo(ContractModel):
    subscription_id: Id
    endpoint: PushEndpoint
    created_at: UtcDatetime


class PushState(ContractModel):
    available: StrictBool
    """False when the server has no keys: nothing can be sent or added."""
    public_key: str | None
    """The server's key, for subscribing. Null when not available."""
    subscriptions: list[PushSubscriptionInfo]
    """The caller's own, newest first."""


class AddPushSubscriptionRequest(ContractModel):
    endpoint: PushEndpoint
    keys: PushKeys
    replaces: PushEndpoint | None
    """Set when the browser changed its address: the old one, which must be the caller's."""


class RemovePushSubscriptionRequest(ContractModel):
    endpoint: PushEndpoint
