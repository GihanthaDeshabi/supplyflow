"""Password hashing with Argon2id. It is deliberately slow, so it runs off the event loop."""

import asyncio

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

_hasher = PasswordHasher()
# Verified when the email is unknown, so response time does not reveal which emails exist.
_DUMMY_HASH = _hasher.hash("no-such-user-password")


def hash_password_sync(password: str) -> str:
    return _hasher.hash(password)


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    def _verify() -> bool:
        try:
            return _hasher.verify(password_hash or _DUMMY_HASH, password)
        except (Argon2Error, InvalidHashError):
            return False

    return await asyncio.to_thread(_verify) and password_hash is not None
