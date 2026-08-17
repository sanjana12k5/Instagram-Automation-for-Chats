from unittest.mock import MagicMock
from app.utils.rate_limiter import RateLimiter


def test_rate_limiter_acquire_allowed():
    mock_redis = MagicMock()
    # Mock pipeline return values for zremrangebyscore and zcard
    mock_pipe = MagicMock()
    mock_pipe.execute.return_value = [0, 2]  # Current count = 2 (< 10)
    mock_redis.pipeline.return_value = mock_pipe

    limiter = RateLimiter(redis_conn=mock_redis)
    allowed, wait_time = limiter.acquire()

    assert allowed is True
    assert wait_time == 0.0


def test_rate_limiter_acquire_blocked():
    mock_redis = MagicMock()
    mock_pipe = MagicMock()
    mock_pipe.execute.return_value = [0, 10]  # Current count = 10 (>= 10)
    mock_redis.pipeline.return_value = mock_pipe

    # Mock zrange returning oldest timestamp
    mock_redis.zrange.return_value = [("req_1", 100.0)]

    limiter = RateLimiter(redis_conn=mock_redis)
    allowed, wait_time = limiter.acquire()

    assert allowed is False
    assert wait_time > 0


def test_rate_limiter_record_retry_after():
    mock_redis = MagicMock()
    mock_pipe = MagicMock()
    mock_redis.pipeline.return_value = mock_pipe

    limiter = RateLimiter(redis_conn=mock_redis)
    limiter.record_retry_after(60)

    assert mock_pipe.zadd.call_count == limiter.max_requests
    assert mock_pipe.execute.call_count == 1
