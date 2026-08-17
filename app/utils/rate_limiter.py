import time
import logging
from typing import Optional
import redis
from app.config import settings

logger = logging.getLogger(__name__)

# Redis client for rate limiter
redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


class RateLimiter:
    """
    Sliding window rate limiter using Redis sorted sets.
    Ensures no more than RATE_LIMIT_REQUESTS (10) calls per RATE_LIMIT_WINDOW_SECONDS (60s).
    """

    def __init__(self, redis_conn: redis.Redis = redis_client):
        self.redis = redis_conn
        self.max_requests = settings.RATE_LIMIT_REQUESTS
        self.window_seconds = settings.RATE_LIMIT_WINDOW_SECONDS
        self.key = "dm_rate_limiter"

    def acquire(self) -> tuple[bool, float]:
        """
        Attempts to acquire a rate limit slot.
        Returns tuple of (allowed: bool, wait_time: float).
        If allowed is False, wait_time indicates seconds to sleep before retrying.
        """
        now = time.time()
        clear_before = now - self.window_seconds
        
        try:
            pipe = self.redis.pipeline()
            pipe.zremrangebyscore(self.key, 0, clear_before)
            pipe.zcard(self.key)
            results = pipe.execute()
            
            current_count = results[1]
            if current_count < self.max_requests:
                # Add current request timestamp
                self.redis.zadd(self.key, {str(now): now})
                # Set TTL on key
                self.redis.expire(self.key, self.window_seconds + 5)
                return True, 0.0
            else:
                # Calculate wait time based on oldest element in window
                oldest = self.redis.zrange(self.key, 0, 0, withscores=True)
                if oldest:
                    oldest_ts = oldest[0][1]
                    wait_time = max(0.1, (oldest_ts + self.window_seconds) - now)
                else:
                    wait_time = 1.0
                return False, wait_time
        except Exception as e:
            logger.warning(f"Rate limiter Redis error: {e}. Falling back to default execution.")
            return True, 0.0

    def record_retry_after(self, retry_after_seconds: int):
        """
        Pushes dummy records into the set to force waiting when 429 Retry-After is received.
        """
        now = time.time()
        try:
            # Fill the window up to max_requests with future timestamp expiration
            pipe = self.redis.pipeline()
            for i in range(self.max_requests):
                future_ts = now + retry_after_seconds
                pipe.zadd(self.key, {f"block_{now}_{i}": future_ts})
            pipe.expire(self.key, retry_after_seconds + 5)
            pipe.execute()
        except Exception as e:
            logger.warning(f"Error updating rate limiter with Retry-After: {e}")


rate_limiter = RateLimiter()
