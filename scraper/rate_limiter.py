import random
import time
from dataclasses import dataclass, field
from threading import Lock

from scraper.logging_config import get_logger

logger = get_logger("rate_limiter")


class RateLimitExceeded(Exception):
    pass


@dataclass
class RateLimiter:
    daily_limit: int = 50
    hourly_limit: int = 10
    min_delay: float = 5.0
    max_delay: float = 15.0
    jitter: float = 0.5

    _requests_today: int = field(default=0, init=False)
    _requests_this_hour: int = field(default=0, init=False)
    _last_request: float = field(default=0.0, init=False)
    _day_start: float = field(default_factory=time.time, init=False)
    _hour_start: float = field(default_factory=time.time, init=False)
    _lock: Lock = field(default_factory=Lock, init=False)

    def wait(self) -> float:
        with self._lock:
            now = time.time()

            if now - self._day_start >= 86400:
                self._requests_today = 0
                self._day_start = now
                logger.debug("daily_counter_reset")

            if now - self._hour_start >= 3600:
                self._requests_this_hour = 0
                self._hour_start = now
                logger.debug("hourly_counter_reset")

            if self._requests_today >= self.daily_limit:
                logger.warning(
                    "daily_limit_reached",
                    limit=self.daily_limit,
                    requests=self._requests_today,
                )
                raise RateLimitExceeded(
                    f"Daily limit reached: {self._requests_today}/{self.daily_limit}"
                )

            if self._requests_this_hour >= self.hourly_limit:
                logger.warning(
                    "hourly_limit_reached",
                    limit=self.hourly_limit,
                    requests=self._requests_this_hour,
                )
                raise RateLimitExceeded(
                    f"Hourly limit reached: {self._requests_this_hour}/{self.hourly_limit}"
                )

            elapsed = now - self._last_request
            base_delay = self.min_delay + random.uniform(0, self.max_delay - self.min_delay)
            jitter_val = random.uniform(-self.jitter, self.jitter)
            required_delay = max(0, base_delay + jitter_val)

            if elapsed < required_delay:
                delay = required_delay - elapsed
                logger.debug(
                    "rate_limit_wait",
                    delay_seconds=round(delay, 2),
                    remaining_today=self.daily_limit - self._requests_today,
                    remaining_this_hour=self.hourly_limit - self._requests_this_hour,
                )
                time.sleep(delay)
            else:
                delay = 0

            self._last_request = time.time()
            self._requests_today += 1
            self._requests_this_hour += 1
            return delay

    def get_status(self) -> dict:
        with self._lock:
            now = time.time()
            day_remaining = self.daily_limit - self._requests_today
            hour_remaining = self.hourly_limit - self._requests_this_hour
            return {
                "requests_today": self._requests_today,
                "daily_limit": self.daily_limit,
                "daily_remaining": day_remaining,
                "requests_this_hour": self._requests_this_hour,
                "hourly_limit": self.hourly_limit,
                "hourly_remaining": hour_remaining,
                "day_resets_in_seconds": max(0, 86400 - (now - self._day_start)),
                "hour_resets_in_seconds": max(0, 3600 - (now - self._hour_start)),
            }

    def reset(self) -> None:
        with self._lock:
            self._requests_today = 0
            self._requests_this_hour = 0
            self._last_request = 0.0
            self._day_start = time.time()
            self._hour_start = time.time()
            logger.debug("rate_limiter_reset")


DEFAULT_RATE_LIMITER = RateLimiter()
