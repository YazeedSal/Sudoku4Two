"""argon2id hashing, off the event loop."""

import secrets

from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import settings

_hasher = PasswordHasher(
    time_cost=settings.argon2_time_cost,
    memory_cost=settings.argon2_memory_kib,
    parallelism=settings.argon2_parallelism,
    type=Type.ID,
)
# Each hash takes argon2_memory_kib of memory (64 MB), so only two run at once, which suits
# a server with 512 MB. The others wait their turn.
_limiter = CapacityLimiter(2)
# Verified against when there is no such account, so that both cases take as long.
_dummy_hash = _hasher.hash(secrets.token_urlsafe())


async def hash_password(password: str) -> str:
    return await to_thread.run_sync(_hasher.hash, password, limiter=_limiter)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


async def verify_password(password_hash: str | None, password: str) -> bool:
    ok = await to_thread.run_sync(_verify, password_hash or _dummy_hash, password, limiter=_limiter)
    return ok and password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)
