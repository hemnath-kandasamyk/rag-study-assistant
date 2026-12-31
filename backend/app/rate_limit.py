"""Small in-memory rate limiter (per session and per client IP, per minute).

It keeps the time of recent requests in a list and says "too many requests"
when the list is already full. Old entries are pruned so the memory used stays
bounded even when many different sessions or addresses call the API.
Restarting the server resets all counters.
"""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request

# (bucket, key) -> times of recent requests in that bucket
_requests: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_lock = Lock()
_last_pruned = 0.0

WINDOW_SECONDS = 60
# Sweep the whole table at most once per window, or earlier if it grows large
PRUNE_THRESHOLD = 2000


def _prune_stale(now: float) -> None:
    """Drop buckets that have had no requests in the last window (call with _lock held)."""
    global _last_pruned
    if now - _last_pruned < WINDOW_SECONDS and len(_requests) < PRUNE_THRESHOLD:
        return
    stale_keys = []
    for key, timestamps in _requests.items():
        while timestamps and now - timestamps[0] > WINDOW_SECONDS:
            timestamps.popleft()
        if not timestamps:
            stale_keys.append(key)
    for key in stale_keys:
        _requests.pop(key, None)
    _last_pruned = now


def check_rate_limit(bucket: str, key: str, limit: int) -> None:
    """Allow `limit` requests per minute for this bucket+key, otherwise raise HTTP 429."""
    if limit <= 0:  # 0 or negative means "no limit" (useful for tests)
        return

    now = time.monotonic()
    with _lock:
        _prune_stale(now)
        timestamps = _requests[(bucket, key)]
        # Forget requests older than one minute
        while timestamps and now - timestamps[0] > WINDOW_SECONDS:
            timestamps.popleft()
        if len(timestamps) >= limit:
            retry_after = max(1, int(WINDOW_SECONDS - (now - timestamps[0])))
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Please wait about {retry_after} seconds and try again.",
                headers={"Retry-After": str(retry_after)},
            )
        timestamps.append(now)


def client_ip(request: Request) -> str:
    """The caller's address as seen by the server (used for the per-address limit)."""
    return request.client.host if request.client is not None else "unknown"


def reset_rate_limits() -> None:
    """Clear all counters (used by tests)."""
    global _last_pruned
    with _lock:
        _requests.clear()
        _last_pruned = 0.0
