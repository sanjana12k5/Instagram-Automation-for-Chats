from typing import Optional

RETRY_DELAYS = [2, 4, 8, 16, 32]
MAX_RETRIES = len(RETRY_DELAYS)


def get_retry_delay(retry_count: int) -> Optional[int]:
    """
    Returns exponential backoff retry delay in seconds based on retry_count (0-indexed).
    1st retry (retry_count=0) -> 2s
    2nd retry (retry_count=1) -> 4s
    3rd retry (retry_count=2) -> 8s
    4th retry (retry_count=3) -> 16s
    5th retry (retry_count=4) -> 32s
    Returns None if retry count exceeds MAX_RETRIES.
    """
    if 0 <= retry_count < MAX_RETRIES:
        return RETRY_DELAYS[retry_count]
    return None


def should_retry_status_code(status_code: int) -> bool:
    """
    Determines if a given HTTP status code should trigger a retry.
    Retry on 429 (rate limit) and 500 (server error).
    Do NOT retry on 400 (bad request).
    """
    if status_code in (429, 500):
        return True
    if status_code == 400:
        return False
    # Standard status codes 5xx trigger retries
    if 500 <= status_code < 600:
        return True
    return False
