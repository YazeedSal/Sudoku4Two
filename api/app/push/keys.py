"""The server's VAPID key pair: python -m app.push.keys prints a new one."""

import base64

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02

from app.config import settings

# Used when neither VAPID_SUBJECT nor an https PUBLIC_URL says where to write.
NO_CONTACT = "mailto:admin@example.com"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.rstrip("=") + "=" * (-len(text.rstrip("=")) % 4))


def signer() -> Vapid02 | None:
    key = settings.vapid_private_key.get_secret_value()
    if not key:
        return None
    vapid = Vapid02.from_string(key)
    # The subject is checked with the settings. py-vapid's own check also refuses good ones,
    # such as a host without a dot, and every message would then be lost.
    vapid.conf["no-strict"] = True
    return vapid


def public_key(vapid: Vapid02) -> str:
    """As the browser wants it in pushManager.subscribe."""
    return b64(
        vapid.public_key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
    )


def subject() -> str:
    if settings.vapid_subject:
        return settings.vapid_subject
    url = settings.public_url.rstrip("/")
    return url if url.startswith("https://") else NO_CONTACT


def new_private_key() -> str:
    vapid = Vapid02()
    vapid.generate_keys()
    number = vapid.private_key.private_numbers().private_value
    return b64(number.to_bytes(32, "big"))


if __name__ == "__main__":
    # Only the private key: the public one is worked out from it.
    print(f"VAPID_PRIVATE_KEY={new_private_key()}")
