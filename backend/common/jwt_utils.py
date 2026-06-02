"""JWT (RS256) signing and verification for HotelOS.

The Auth service signs tokens with the RSA **private** key; every other service
(and the API gateway) verifies them with the **public** key only — so no service
needs to call Auth to validate a request. Keys are auto-generated on first use
into the configured paths if they do not already exist (dev convenience).

Access tokens carry the caller's identity and permission claims; refresh tokens
are opaque-ish (minimal claims) and tracked by ``jti`` in Redis for revocation.
"""

import datetime as dt
import uuid
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from common.config import get_settings
from common.errors import AuthError

_RSA_KEY_SIZE = 2048
_RSA_PUBLIC_EXPONENT = 65537


def ensure_keys():
    """Generate the RSA keypair into the configured paths if it is missing."""
    settings = get_settings()
    private_path = Path(settings.jwt_private_key_path)
    public_path = Path(settings.jwt_public_key_path)
    if private_path.exists() and public_path.exists():
        return
    private_path.parent.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=_RSA_PUBLIC_EXPONENT, key_size=_RSA_KEY_SIZE)
    private_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )


def _private_key():
    return Path(get_settings().jwt_private_key_path).read_bytes()


def _public_key():
    return Path(get_settings().jwt_public_key_path).read_bytes()


def _now():
    return dt.datetime.now(dt.timezone.utc)


def create_access_token(subject, email, role, permissions):
    """Sign a short-lived access token carrying identity + permission claims."""
    settings = get_settings()
    issued = _now()
    payload = {
        "sub": str(subject),
        "email": email,
        "role": role,
        "perms": list(permissions),
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": issued,
        "exp": issued + dt.timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(payload, _private_key(), algorithm=settings.jwt_algorithm)


def create_refresh_token(subject):
    """Sign a refresh token; return ``(token, jti, expires_at)``."""
    settings = get_settings()
    issued = _now()
    jti = str(uuid.uuid4())
    expires = issued + dt.timedelta(days=settings.refresh_token_ttl_days)
    payload = {"sub": str(subject), "type": "refresh", "jti": jti, "iat": issued, "exp": expires}
    token = jwt.encode(payload, _private_key(), algorithm=settings.jwt_algorithm)
    return token, jti, expires


def decode_token(token):
    """Verify a token with the public key and return its claims, or raise."""
    settings = get_settings()
    try:
        return jwt.decode(token, _public_key(), algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise AuthError("Token has expired.")
    except jwt.InvalidTokenError:
        raise AuthError("Invalid token.")
