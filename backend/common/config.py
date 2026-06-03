"""Centralised configuration for HotelOS, loaded from the environment / .env.

A single cached :class:`Settings` instance is the source of truth for database,
cache, auth, and integration configuration. Integration keys default to empty
strings, which the adapters treat as "mock mode" — so the whole stack runs with
zero real credentials (``docker compose up`` works out of the box).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings (env vars override the .env file)."""

    # Look in the current dir (Docker WORKDIR) and the repo root (local dev).
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    # -- persistence / cache ------------------------------------------------
    database_url: str = "postgresql+asyncpg://hotelos:hotelos@localhost:5432/hotelos"
    redis_url: str = "redis://localhost:6379/0"

    # -- auth / JWT (RS256) -------------------------------------------------
    jwt_algorithm: str = "RS256"
    jwt_private_key_path: str = "infra/keys/jwt_private.pem"
    jwt_public_key_path: str = "infra/keys/jwt_public.pem"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7

    # -- legacy dashboard token --------------------------------------------
    api_token: str = "hotelos-dev-secret-token"

    # -- internal service-to-service URLs ----------------------------------
    # Reception calls Auth to provision/deactivate temporary guest accounts.
    auth_internal_url: str = "http://auth:8001"

    # -- integrations (blank => mock mode) ---------------------------------
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    sendgrid_api_key: str = ""
    sendgrid_from_email: str = "no-reply@hotelos.dev"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    livekit_api_key: str = "devkey"
    livekit_api_secret: str = ""
    livekit_url: str = "http://livekit:7880"
    livekit_ws_url: str = "ws://localhost:7880"
    openweather_api_key: str = ""
    google_maps_api_key: str = ""
    exchangerate_api_key: str = ""

    # -- media storage (photo evidence) ------------------------------------
    # "minio" uses the S3-compatible MinIO container; if it is unreachable the
    # media service transparently falls back to "local" filesystem storage
    # (a Docker volume), keeping the zero-credentials promise.
    media_backend: str = "minio"  # "minio" | "local"
    media_local_dir: str = "/app/media"
    minio_endpoint: str = "minio:9000"  # host:port on the compose network
    minio_access_key: str = "hotelos"
    minio_secret_key: str = "hotelos-minio-secret"
    minio_bucket: str = "hotelos-media"
    minio_secure: bool = False  # plain HTTP inside the compose network


@lru_cache
def get_settings():
    """Return the process-wide cached :class:`Settings` instance."""
    return Settings()
