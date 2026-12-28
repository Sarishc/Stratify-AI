"""Redis client and fixed-window rate limiting."""
import time

import redis

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import log

client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=3, socket_connect_timeout=3)


def rate_limit(bucket: str, key: str, limit: int, window_seconds: int) -> None:
    """Raise 429 past `limit` calls per window. Redis being down is a 503, never an open door."""
    if not get_settings().rate_limit_enabled:
        return
    now = int(time.time())
    name = f"rl:{bucket}:{key}:{now // window_seconds}"
    try:
        pipe = client.pipeline()
        pipe.incr(name)
        pipe.expire(name, window_seconds)
        count = pipe.execute()[0]
    except redis.RedisError as exc:
        log.error("rate_limit_unavailable", bucket=bucket, error_type=type(exc).__name__)
        raise AppError(503, "unavailable", "The service is temporarily unavailable. Please try again.") from exc
    if count > limit:
        retry = window_seconds - now % window_seconds
        raise AppError(429, "rate_limited", f"Too many requests. Try again in {retry} seconds.",
                       {"Retry-After": str(retry)})
