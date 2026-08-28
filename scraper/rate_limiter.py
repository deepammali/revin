import logging
import random
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class RateLimiter:
    min_delay: float = 3.0
    max_delay: float = 8.0
    jitter: float = 0.5
    _last_request: float = field(default=0.0, init=False)
    _lock: Lock = field(default_factory=Lock, init=False)

    def wait(self) -> float:
        with self._lock:
            elapsed = time.time() - self._last_request
            if elapsed >= self.min_delay:
                delay: float = 0.0
            else:
                delay = self.min_delay - elapsed

            if delay > 0:
                jitter = random.uniform(-self.jitter, self.jitter)
                delay = max(0, delay + jitter)
                logger.debug(f"Rate limiting: waiting {delay:.2f}s")
                time.sleep(delay)

            self._last_request = time.time()
            return delay

    def reset(self) -> None:
        with self._lock:
            self._last_request = 0.0


@dataclass
class BrowserFingerprint:
    user_agent: str
    viewport: dict
    locale: str
    timezone_id: str
    screen: dict = field(default_factory=lambda: {"width": 1920, "height": 1080})
    device_scale_factor: float = 1.0
    is_mobile: bool = False
    has_touch: bool = False

    @classmethod
    def chrome_linux(cls) -> "BrowserFingerprint":
        return cls(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/Los_Angeles",
        )

    @classmethod
    def chrome_windows(cls) -> "BrowserFingerprint":
        return cls(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/New_York",
        )

    @classmethod
    def chrome_mac(cls) -> "BrowserFingerprint":
        return cls(
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/Los_Angeles",
        )

    @classmethod
    def random(cls) -> "BrowserFingerprint":
        fingerprints = [cls.chrome_linux(), cls.chrome_windows(), cls.chrome_mac()]
        return random.choice(fingerprints)


DEFAULT_RATE_LIMITER = RateLimiter()