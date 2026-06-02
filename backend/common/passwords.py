"""Password hashing for HotelOS, using Argon2id (argon2-cffi).

Argon2id is the modern, memory-hard default recommended for password storage.
"""

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

_hasher = PasswordHasher()


def hash_password(plain):
    """Return an Argon2id hash for ``plain`` (includes salt + parameters)."""
    return _hasher.hash(plain)


def verify_password(stored_hash, plain):
    """Return True if ``plain`` matches ``stored_hash``; False otherwise."""
    try:
        return _hasher.verify(stored_hash, plain)
    except Argon2Error:
        return False
