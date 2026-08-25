"""
redis_client.py - Redis connection with fail-open strategy.

Fail-open means: if Redis is unavailable, operations gracefully
fall back to the database instead of crashing the application.
"""
import os
import json
import logging
import redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
CACHE_TTL = 60  # seconds — seat availability cache lifetime

# Single Redis connection pool shared across all requests
_redis_client = None


def get_redis() -> redis.Redis | None:
    """
    Returns the Redis client, or None if Redis is unavailable.
    This is the fail-open pattern: caller must handle None.
    """
    global _redis_client
    if _redis_client is None:
        try:
            _redis_client = redis.from_url(
                REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            _redis_client.ping()  # Validate connection
            logger.info("Redis connected successfully")
        except RedisError as e:
            logger.warning(f"Redis unavailable at startup: {e}. Using fail-open mode.")
            _redis_client = None
    return _redis_client


def cache_get(key: str) -> dict | list | None:
    """
    Get a value from Redis cache.
    Returns None on cache miss OR if Redis is down (fail-open).
    """
    client = get_redis()
    if client is None:
        return None  # Fail-open: treat as cache miss
    try:
        value = client.get(key)
        if value:
            return json.loads(value)
        return None
    except RedisError as e:
        logger.warning(f"Redis GET failed for key {key}: {e}. Falling back to DB.")
        return None  # Fail-open: do not crash


def cache_set(key: str, value: dict | list, ttl: int = CACHE_TTL) -> bool:
    """
    Store a value in Redis cache.
    Returns False silently if Redis is down (fail-open).
    """
    client = get_redis()
    if client is None:
        return False
    try:
        client.setex(key, ttl, json.dumps(value))
        return True
    except RedisError as e:
        logger.warning(f"Redis SET failed for key {key}: {e}. Skipping cache write.")
        return False  # Fail-open: app continues without cache


def cache_delete(key: str) -> bool:
    """
    Invalidate a cache entry (called after booking/cancellation changes seat state).
    """
    client = get_redis()
    if client is None:
        return False
    try:
        client.delete(key)
        return True
    except RedisError as e:
        logger.warning(f"Redis DELETE failed for key {key}: {e}")
        return False


def seats_cache_key(event_id: int) -> str:
    """Standardised Redis key for event seat availability."""
    return f"event:{event_id}:seats"
