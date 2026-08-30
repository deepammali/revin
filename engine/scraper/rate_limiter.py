"""
Rate limiter for the LinkedIn scraper.

Tracks requests-per-day and requests-per-hour; raises
`RateLimitExceeded` when a limit is hit. Optionally sleeps a random
delay between requests. Used as a guard around outbound API calls.

The runtime currently doesn't wire this in (the `HybridLinkedInScraper`
constructor doesn't take a `rate_limiter` parameter), but the class is
kept here so it can be re-enabled without rewriting. Tests in
`tests/test_scraper.py::TestRateLimiter` cover the API.

Typical usage:

    limiter = RateLimiter(daily_limit=50, hourly_limit=10,
                          min_delay_seconds=5.0, max_delay_seconds=15.0)
    limiter.wait()        # blocks until allowed, then records
"""

from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from scraper.logging_config import get_logger


logger = get_logger("rate_limiter")


class RateLimitExceeded(Exception):
    """Raised when the configured daily or hourly limit is exceeded."""


@dataclass
class RateLimitState:
    requests_today: int = 0
    requests_this_hour: int = 0
    day_start: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    hour_start: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class RateLimiter:
    """Thread-safe rate limiter with daily + hourly caps and optional delays."""

    def __init__(
        self,
        daily_limit: int = 50,
        hourly_limit: int = 10,
        min_delay_seconds: float = 5.0,
        max_delay_seconds: float = 15.0,
    ) -> None:
        self.daily_limit = daily_limit
        self.hourly_limit = hourly_limit
        self.min_delay_seconds = min_delay_seconds
        self.max_delay_seconds = max_delay_seconds
        self._state = RateLimitState()
        self._lock = threading.RLock()

    def wait(self) -> None:
        """Block until a request is allowed, then record one."""
        with self._lock:
            self._rollover_if_needed()
            if self._state.requests_today >= self.daily_limit:
                raise RateLimitExceeded(
                    f"Daily limit reached: {self._state.requests_today}/{self.daily_limit}"
                )
            if self._state.requests_this_hour >= self.hourly_limit:
                raise RateLimitExceeded(
                    f"Hourly limit reached: {self._state.requests_this_hour}/{self.hourly_limit}"
                )
            self._state.requests_today += 1
            self._state.requests_this_hour += 1
        # Sleep outside the lock so concurrent callers aren't blocked.
        delay = random.uniform(self.min_delay_seconds, self.max_delay_seconds)
        if delay > 0:
            time.sleep(delay)

    def reset(self) -> None:
        with self._lock:
            self._state = RateLimitState()
            logger.debug("rate_limiter_reset")

    def get_status(self) -> dict:
        with self._lock:
            self._rollover_if_needed()
            return {
                "daily_limit": self.daily_limit,
                "hourly_limit": self.hourly_limit,
                "requests_today": self._state.requests_today,
                "requests_this_hour": self._state.requests_this_hour,
            }

    def _rollover_if_needed(self) -> None:
        now = datetime.now(timezone.utc)
        if (now - self._state.day_start).total_seconds() >= 86400:
            self._state.requests_today = 0
            self._state.day_start = now
        if (now - self._state.hour_start).total_seconds() >= 3600:
            self._state.requests_this_hour = 0
            self._state.hour_start = now


DEFAULT_RATE_LIMITER = RateLimiter()
