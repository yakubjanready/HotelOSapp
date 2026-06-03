"""Password hashing for HotelOS, using Argon2id (argon2-cffi).

Argon2id is the modern, memory-hard default recommended for password storage.
"""

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

_hasher = PasswordHasher()

# Unambiguous alphabet for one-time guest passwords (no 0/O/1/l/I) so the
# printed receipt is easy to read and type.
_READABLE_ALPHABET = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_password(length=10):
    """Return a cryptographically random, human-readable password."""
    return "".join(secrets.choice(_READABLE_ALPHABET) for _ in range(length))


def hash_password(plain):
    """Return an Argon2id hash for ``plain`` (includes salt + parameters)."""
    return _hasher.hash(plain)


def verify_password(stored_hash, plain):
    """Return True if ``plain`` matches ``stored_hash``; False otherwise."""
    try:
        return _hasher.verify(stored_hash, plain)
    except Argon2Error:
        return False
