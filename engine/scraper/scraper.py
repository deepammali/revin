import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page

from scraper.auth.credentials import Credentials, AuthenticationError
from scraper.auth.session import SessionManager
from scraper.auth.challenges import detect_challenge
from scraper.browser import BrowserManager, scroll_to_bottom, ViewportDict
from scraper.config import DEFAULT_CONFIG, ScraperConfig
from scraper.extractors import (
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
from scraper.human_behavior import pre_scrape_behavior
from scraper.logging_config import get_logger
from scraper.models import ProfileData, ScrapeResult
from scraper.rate_limiter import DEFAULT_RATE_LIMITER, RateLimiter
from scraper.storage import ProfileStorage

logger = get_logger("scraper")


@dataclass
class ScraperContext:
    page: Page
    profile: ProfileData
    start_time: float


class LinkedInScraper:
    def __init__(
        self,
        cookie_file: str = "cookies.json",
        config: Optional[ScraperConfig] = None,
        rate_limiter: Optional[RateLimiter] = None,
        credentials: Optional[Credentials] = None,
        storage: Optional[ProfileStorage] = None,
    ):
        self.config = config or DEFAULT_CONFIG
        self.browser_manager = BrowserManager(self.config.browser)
        self.rate_limiter = rate_limiter or DEFAULT_RATE_LIMITER
        self.storage = storage or ProfileStorage()

        if credentials:
            self.session_manager = SessionManager(
                credentials=credentials,
                storage_state_path=self.config.auth.storage_state_path,
                cookie_file=cookie_file,
                email_selector=self.config.auth.email_selector,
                password_selector=self.config.auth.password_selector,
                submit_selector=self.config.auth.submit_selector,
                remember_selector=self.config.auth.remember_selector,
                login_timeout=self.config.auth.login_timeout,
            )
        else:
            self.session_manager = None

    def _clean_url(self, url: str) -> str:
        match = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if match:
            username = match.group(1)
            return f"https://www.linkedin.com/in/{username}/"
        return url

    def _extract_slug(self, url: str) -> str:
        match = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if match:
            return match.group(1)
        return url

    def scrape_profile(self, url: str) -> ScrapeResult:
        clean_url = self._clean_url(url)
        slug = self._extract_slug(clean_url)
        start_time = time.time()

        logger.info("scrape_started", url=clean_url, slug=slug)

        try:
            with self.browser_manager as bm:
                # Use saved session (storage_state.json) if available, else session_manager, else no auth
                storage_state_path = Path(self.config.auth.storage_state_path)
                if storage_state_path.exists():
                    logger.info("context_creating_with_storage_state", path=str(storage_state_path))
                    context = bm._browser.new_context(
                        storage_state=str(storage_state_path),
                        user_agent=self.config.browser.user_agent,
                        viewport=ViewportDict(width=self.config.browser.viewport["width"], height=self.config.browser.viewport["height"]),
                        locale=self.config.browser.locale,
                        timezone_id=self.config.browser.timezone_id,
                    )
                    from scraper.browser import STEALTH_JS
                    context.add_init_script(STEALTH_JS)
                elif self.session_manager:
                    logger.info("session_creating")
                    context = self.session_manager.get_context(
                        bm._browser,
                        user_agent=self.config.browser.user_agent,
                        viewport=self.config.browser.viewport,
                        locale=self.config.browser.locale,
                        timezone_id=self.config.browser.timezone_id,
                    )
                else:
                    logger.info("context_creating_no_auth")
                    context = bm.create_context()

                page = context.new_page()
                logger.info("page_created")

                if not self._navigate_to_profile(page, clean_url):
                    context.close()
                    return self._failed_result(clean_url, "navigation_failed", "Failed to load profile")

                logger.info("page_loaded", url=page.url, title=page.title())

                challenge = detect_challenge(page)
                if challenge:
                    logger.warning("challenge_detected", type=challenge.type, url=page.url)
                    context.close()
                    return self._failed_result(
                        clean_url,
                        challenge.type,
                        f"Challenge detected: {challenge.type}",
                    )

                pre_scrape_behavior(page)

                profile = ProfileData()
                profile.metadata.url = clean_url

                logger.info("extraction_started")
                self._extract_all(page, profile)

                profile.metadata.duration_ms = int((time.time() - start_time) * 1000)
                profile.metadata.status = (
                    "complete" if profile.metadata.extracted_fields else "partial"
                )

                final_url = page.url
                final_title = page.title()

                try:
                    state_path = self.config.auth.storage_state_path
                    context.storage_state(path=state_path)
                    logger.info("session_refreshed", path=state_path)
                except Exception as e:
                    logger.error("session_refresh_failed", error=str(e))

                context.close()

                result = ScrapeResult(
                    success=True,
                    profile=profile,
                    diagnostics={"final_url": final_url, "title": final_title},
                )

                logger.info(
                    "scrape_completed",
                    status=profile.metadata.status,
                    extracted_fields=profile.metadata.extracted_fields,
                    duration_ms=profile.metadata.duration_ms,
                )

                try:
                    profile_id = self.storage.save_profile(
                        profile_data=profile.to_dict(),
                        url=clean_url,
                        metadata=profile.metadata.__dict__,
                    )
                    logger.info("profile_saved", profile_id=profile_id)
                except Exception as e:
                    logger.error("profile_save_failed", error=str(e))

                return result

        except AuthenticationError as e:
            logger.error("auth_error", error=str(e))
            return self._failed_result(clean_url, "auth_failed", str(e))
        except Exception as e:
            logger.exception("scrape_failed", error=str(e), url=clean_url)
            return self._failed_result(clean_url, "exception", str(e))

    def _navigate_to_profile(self, page: Page, url: str) -> bool:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.config.browser.timeout)
            page.wait_for_timeout(3000)
            return True
        except Exception as e:
            logger.error("navigation_failed", url=url, error=str(e))
            return False

    def _extract_all(self, page: Page, profile: ProfileData) -> None:
        extractors = [
            ("header", extract_header),
            ("about", extract_about),
            ("experience", extract_experience),
            ("education", extract_education),
            ("skills", extract_skills),
            ("recommendations", extract_recommendations),
            ("projects", extract_projects),
            ("honors", extract_honors),
            ("contact_info", extract_contact_info),
            ("profile_picture", extract_profile_picture),
        ]

        for name, extractor in extractors:
            try:
                start = time.time()
                extractor(page, profile)
                elapsed_ms = int((time.time() - start) * 1000)
                fields_found = [
                    f for f in profile.metadata.extracted_fields if name in f
                ]
                logger.debug(
                    "extraction_completed",
                    section=name,
                    fields_found=fields_found,
                    duration_ms=elapsed_ms,
                )
            except Exception as e:
                logger.error("extraction_failed", section=name, error=str(e))

    def _failed_result(self, url: str, reason: str, error: str) -> ScrapeResult:
        slug = self._extract_slug(url)
        try:
            self.storage.save_profile(
                profile_data={"header": {}, "about": "", "experience": [], "education": [], "skills": []},
                url=url,
                metadata={
                    "status": "failed",
                    "error": error,
                    "failure_reason": reason,
                    "extracted_fields": [],
                    "warnings": [],
                    "duration_ms": 0,
                    "diagnostics": {},
                },
            )
        except Exception as e:
            logger.error("failed_profile_save_error", error=str(e))

        return ScrapeResult(
            success=False,
            error=error,
            failure_reason=reason,
            diagnostics={"url": url},
        )
