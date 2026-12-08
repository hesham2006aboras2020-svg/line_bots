"""Thread-safe in-process cooldown and sliding-window rate limiter."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Callable


class RateLimitExceeded(Exception):
    def __init__(self, retry_after: float) -> None:
        self.retry_after = max(0.0, retry_after)
        super().__init__(f"Rate limit exceeded; retry in {self.retry_after:.2f}s.")


@dataclass(frozen=True, slots=True)
class RateLimit:
    max_calls: int
    window_seconds: float
    cooldown_seconds: float = 0.0

    def __post_init__(self) -> None:
        if self.max_calls < 1:
            raise ValueError("max_calls must be positive")
        if self.window_seconds <= 0 or self.cooldown_seconds < 0:
            raise ValueError("Invalid rate-limit duration")


class RateLimiter:
    """Limits calls by a caller-supplied key, safe across worker threads."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._last_call: dict[str, float] = {}

    def acquire(self, key: str, limit: RateLimit) -> None:
        if not key:
            raise ValueError("Rate-limit key is required")
        now = self._clock()
        with self._lock:
            events = self._events[key]
            cutoff = now - limit.window_seconds
            while events and events[0] <= cutoff:
                events.popleft()

            last = self._last_call.get(key)
            if last is not None:
                remaining = limit.cooldown_seconds - (now - last)
                if remaining > 0:
                    raise RateLimitExceeded(remaining)

            if len(events) >= limit.max_calls:
                raise RateLimitExceeded(
                    max(0.0, limit.window_seconds - (now - events[0]))
                )

            events.append(now)
            self._last_call[key] = now

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
                self._last_call.clear()
            else:
                self._events.pop(key, None)
                self._last_call.pop(key, None)
