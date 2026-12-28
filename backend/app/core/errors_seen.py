"""Counts error lines by name, so the operator can be told about them. Never the details, only the event's name."""
import redis

KEY = "stratify:errors"
_client: redis.Redis | None = None


def count(event: str) -> None:
    global _client
    from app.core.config import get_settings  # noqa: PLC0415 - logging is set up before the settings are read
    try:
        if _client is None:
            _client = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.3, socket_connect_timeout=0.3)
        _client.hincrby(KEY, event[:80], 1)
        _client.expire(KEY, 86400)
    except (redis.RedisError, ValueError):
        pass  # the line itself is still written; GET /api/v1/status shows that Redis is down
