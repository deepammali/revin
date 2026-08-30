from dataclasses import dataclass, field
from typing import Dict


@dataclass
class BrowserConfig:
    headless: bool = True
    timeout: int = 15000
    wait_timeout: int = 10000
    scroll_pause: int = 1000
    user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    viewport: Dict[str, int] = field(default_factory=lambda: {"width": 1920, "height": 1080})
    locale: str = "en-US"
    timezone_id: str = "America/Los_Angeles"


@dataclass
class AuthConfig:
    storage_state_path: str = "storage_state.json"
    cookie_file: str = "cookies.json"
    headless: bool = True


@dataclass
class ScraperConfig:
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)


DEFAULT_CONFIG = ScraperConfig()
