import logging
import re
import time
from dataclasses import dataclass
from typing import Optional

from playwright.sync_api import BrowserContext, Page

from .auth import load_cookies, validate_cookies, add_cookies_to_context
from .browser import BrowserManager, navigate_and_wait, scroll_to_bottom
from .config import DEFAULT_CONFIG, ScraperConfig
from .extractors import (
    extract_header,
    extract_about,
    extract_experience,
    extract_education,
    extract_skills,
    extract_recommendations,
    extract_projects,
    extract_honors,
    extract_contact_info,
    extract_profile_picture,
)
from .models import ProfileData, ScrapeResult
from .rate_limiter import DEFAULT_RATE_LIMITER, RateLimiter

logger = logging.getLogger(__name__)


@dataclass
class ScraperContext:
    page: Page
    profile: ProfileData
    start_time: float


class LinkedInScraper:
    def __init__(
        self,
        cookie_file: str,
        config: Optional[ScraperConfig] = None,
        rate_limiter: Optional[RateLimiter] = None,
    ):
        self.cookie_file = cookie_file
        self.config = config or DEFAULT_CONFIG
        self.browser_manager = BrowserManager(self.config.browser)
        self.rate_limiter = rate_limiter or DEFAULT_RATE_LIMITER

    def _clean_url(self, url: str) -> str:
        match = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if match:
            username = match.group(1)
            return f"https://www.linkedin.com/in/{username}/"
        return url

    def _validate_auth(self) -> Optional[str]:
        cookies = load_cookies(self.cookie_file)
        result = validate_cookies(cookies)
        for warning in result.warnings:
            logger.warning(warning)
        if not result.valid:
            return f"Missing critical cookies: {', '.join(result.missing_critical)}"
        return None

    def scrape_profile(self, url: str) -> ScrapeResult:
        clean_url = self._clean_url(url)
        start_time = time.time()

        auth_error = self._validate_auth()
        if auth_error:
            return ScrapeResult(
                success=False,
                error=auth_error,
                failure_reason="invalid_cookies",
                diagnostics={"url": clean_url},
            )

        cookies = load_cookies(self.cookie_file)

        # Rate limiting
        self.rate_limiter.wait()

        try:
            with self.browser_manager as bm:
                context = bm.create_context()
                add_cookies_to_context(context, cookies)

                page = context.new_page()

                if not navigate_and_wait(page, "https://www.linkedin.com", wait_until="domcontentloaded"):
                    return ScrapeResult(
                        success=False,
                        error="Failed to load LinkedIn homepage",
                        failure_reason="navigation_failed",
                        diagnostics={"url": "https://www.linkedin.com"},
                    )

                if not navigate_and_wait(page, clean_url, wait_until="domcontentloaded"):
                    return ScrapeResult(
                        success=False,
                        error=f"Failed to load profile: {clean_url}",
                        failure_reason="navigation_failed",
                        diagnostics={"url": clean_url},
                    )

                page.wait_for_timeout(3000)

                if self._is_authwall(page):
                    return ScrapeResult(
                        success=False,
                        error="Authwall detected - cookies invalid or expired",
                        failure_reason="authwall",
                        diagnostics={"final_url": page.url, "title": page.title()},
                    )

                if self._is_profile_not_found(page):
                    return ScrapeResult(
                        success=False,
                        error="Profile not found or private",
                        failure_reason="profile_not_found",
                        diagnostics={"final_url": page.url, "title": page.title()},
                    )

                scroll_to_bottom(page, self.config.browser.scroll_pause)

                profile = ProfileData()
                profile.metadata.url = clean_url

                ctx = ScraperContext(page=page, profile=profile, start_time=start_time)

                extract_header(page, profile)
                extract_about(page, profile)
                extract_experience(page, profile)
                extract_education(page, profile)
                extract_skills(page, profile)
                extract_recommendations(page, profile)
                extract_projects(page, profile)
                extract_honors(page, profile)
                extract_contact_info(page, profile)
                extract_profile_picture(page, profile)

                profile.metadata.duration_ms = int((time.time() - start_time) * 1000)
                profile.metadata.status = "complete" if profile.metadata.extracted_fields else "partial"

                context.close()

                return ScrapeResult(
                    success=True,
                    profile=profile,
                    diagnostics={"final_url": page.url, "title": page.title()},
                )

        except Exception as e:
            logger.exception("Scraping failed")
            return ScrapeResult(
                success=False,
                error=str(e),
                failure_reason="exception",
                diagnostics={"url": clean_url, "exception": type(e).__name__},
            )

    def _is_authwall(self, page: Page) -> bool:
        return "authwall" in page.url or page.title() == "Sign In | LinkedIn"

    def _is_profile_not_found(self, page: Page) -> bool:
        return "Profile Not Found" in page.title() or "may be private" in page.content()