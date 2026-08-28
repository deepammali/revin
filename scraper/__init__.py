from .scraper import LinkedInScraper
from .models import ProfileData, ScrapeResult
from .config import ScraperConfig, BrowserConfig, SelectorConfig, DEFAULT_CONFIG

__version__ = "2.0.0"

__all__ = [
    "LinkedInScraper",
    "ProfileData",
    "ScrapeResult",
    "ScraperConfig",
    "BrowserConfig",
    "SelectorConfig",
    "DEFAULT_CONFIG",
]