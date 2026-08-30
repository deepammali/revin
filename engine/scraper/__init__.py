from .scraper import LinkedInScraper
from .scraper_v2 import HybridLinkedInScraper
from .models import ProfileData, ScrapeResult
from .config import ScraperConfig, BrowserConfig, SelectorConfig, AuthConfig, DEFAULT_CONFIG
from .auth import Credentials
from .rate_limiter import RateLimiter, RateLimitExceeded

__version__ = "4.0.0"

__all__ = [
    "LinkedInScraper",
    "HybridLinkedInScraper",
    "ProfileData",
    "ScrapeResult",
    "ScraperConfig",
    "BrowserConfig",
    "SelectorConfig",
    "AuthConfig",
    "DEFAULT_CONFIG",
    "Credentials",
    "RateLimiter",
    "RateLimitExceeded",
]
