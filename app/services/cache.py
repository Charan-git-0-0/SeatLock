"""
services/cache.py - Redis cache-aside pattern with fail-open fallback.

Cache-aside pattern:
  1. Check Redis first (fast path: ~1.9ms)
  2. On miss, query PostgreSQL (slow path: ~12ms)
  3. Store result in Redis for next request
  4. Invalidate cache when data changes (booking/cancellation)

Fail-open strategy:
  - If Redis is down, silently fall back to DB
  - App degrades gracefully (slower) but never crashes
"""
import logging
from sqlalchemy.orm import Session
from app import models
from app.redis_client import cache_get, cache_set, cache_delete, seats_cache_key

logger = logging.getLogger(__name__)


def get_seats_with_cache(event_id: int, db: Session) -> list[dict]:
    """
    Fetch seat availability for an event.
    Checks Redis first; falls back to PostgreSQL on miss or Redis failure.
    """
    cache_key = seats_cache_key(event_id)

    # ── Step 1: Try Redis cache ──────────────────────────────────────────────
    cached_seats = cache_get(cache_key)
    if cached_seats is not None:
        logger.debug(f"Cache HIT for event {event_id}")
        return cached_seats  # ~1.9ms response

    # ── Step 2: Cache miss — query PostgreSQL ────────────────────────────────
    logger.debug(f"Cache MISS for event {event_id} — querying DB")
    seats = (
        db.query(models.Seat)
        .filter(models.Seat.event_id == event_id)
        .order_by(models.Seat.seat_number)
        .all()
    )
    seats_data = [s.to_dict() for s in seats]

    # ── Step 3: Store in Redis for next request (TTL: 60s) ──────────────────
    cache_set(cache_key, seats_data)  # Silently skipped if Redis is down

    return seats_data  # ~12ms response (DB query)


def invalidate_seat_cache(event_id: int):
    """
    Remove cached seat data when a booking or cancellation changes availability.
    Called after every successful book/cancel operation.
    """
    key = seats_cache_key(event_id)
    deleted = cache_delete(key)
    if deleted:
        logger.debug(f"Cache invalidated for event {event_id}")
