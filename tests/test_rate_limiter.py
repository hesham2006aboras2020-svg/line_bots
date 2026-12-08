import pytest

from line_guard.rate_limiter import RateLimit, RateLimiter, RateLimitExceeded


def test_sliding_window_and_cooldown():
    now = [100.0]
    limiter = RateLimiter(clock=lambda: now[0])
    rule = RateLimit(max_calls=2, window_seconds=10, cooldown_seconds=1)

    limiter.acquire("account-a:group-a", rule)
    with pytest.raises(RateLimitExceeded):
        limiter.acquire("account-a:group-a", rule)

    now[0] += 1.1
    limiter.acquire("account-a:group-a", rule)
    now[0] += 1.1
    with pytest.raises(RateLimitExceeded):
        limiter.acquire("account-a:group-a", rule)

    now[0] += 8
    limiter.acquire("account-a:group-a", rule)


def test_rate_limit_validation():
    with pytest.raises(ValueError):
        RateLimit(max_calls=0, window_seconds=5)


def test_reset_only_clears_selected_key():
    now = [10.0]
    limiter = RateLimiter(clock=lambda: now[0])
    rule = RateLimit(max_calls=1, window_seconds=10)
    limiter.acquire("a", rule)
    limiter.acquire("b", rule)
    limiter.reset("a")
    limiter.acquire("a", rule)
    with pytest.raises(RateLimitExceeded):
        limiter.acquire("b", rule)
