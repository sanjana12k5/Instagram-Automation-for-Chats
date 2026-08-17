from app.services.retry_service import get_retry_delay, should_retry_status_code


def test_retry_delays():
    # Exact required delays: 2s, 4s, 8s, 16s, 32s
    assert get_retry_delay(0) == 2
    assert get_retry_delay(1) == 4
    assert get_retry_delay(2) == 8
    assert get_retry_delay(3) == 16
    assert get_retry_delay(4) == 32
    assert get_retry_delay(5) is None  # Retries exhausted


def test_should_retry_status_codes():
    # Retry on 429 and 500
    assert should_retry_status_code(429) is True
    assert should_retry_status_code(500) is True
    assert should_retry_status_code(503) is True

    # Do not retry on 400
    assert should_retry_status_code(400) is False
