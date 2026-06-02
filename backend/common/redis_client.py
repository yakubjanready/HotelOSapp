"""Shared async Redis client for HotelOS (presence, sessions, cache).

Redis holds only *ephemeral* state — refresh-token revocation, presence, cache.
Domain events still flow exclusively through the custom broker.
"""

import redis.asyncio as aioredis

from common.config import get_settings

_client = None


def get_redis():
    """Return a process-wide async Redis client built from the settings URL."""
    global _client
    if _client is None:
        _client = aioredis.from_url(get_settings().redis_url, decode_responses=True)
    return _client
