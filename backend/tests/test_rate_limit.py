"""Unit tests for the in-memory rate limiter's memory management."""

from app import rate_limit


def test_old_buckets_are_pruned_so_memory_stays_bounded(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: now[0])

    rate_limit.check_rate_limit("chat", "old-session", 5)
    assert ("chat", "old-session") in rate_limit._requests

    # More than a minute later the old bucket is empty and removed on the next sweep
    now[0] += rate_limit.WINDOW_SECONDS + 1
    rate_limit.check_rate_limit("chat", "new-session", 5)

    assert ("chat", "old-session") not in rate_limit._requests
    assert ("chat", "new-session") in rate_limit._requests


def test_limit_of_zero_or_less_means_no_limit():
    for _ in range(50):
        rate_limit.check_rate_limit("chat", "anyone", 0)
        rate_limit.check_rate_limit("chat", "anyone", -1)
    assert ("chat", "anyone") not in rate_limit._requests
