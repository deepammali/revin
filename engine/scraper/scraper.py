import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page

from scraper.auth.challenges import detect_challenge
from scraper.browser import BrowserManager, ViewportDict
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

from revapi.db import ProfileStorage, make_storage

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
        storage: Optional[ProfileStorage] = None,
        database_url: Optional[str] = None,
    ):
        self.config = config or DEFAULT_CONFIG
        self.browser_manager = BrowserManager(self.config.browser)
        if storage is None:
            url = database_url or "sqlite:///data/profiles.db"
            storage = make_storage(url)
        self.storage = storage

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
                    self._save_to_storage(slug, clean_url, profile)
                    logger.info("profile_saved", slug=slug)
                except Exception as e:
                    logger.error("profile_save_failed", error=str(e))

                return result

        except Exception as e:
            logger.exception("scrape_failed", error=str(e), url=clean_url)
            return self._failed_result(clean_url, "exception", str(e))

    def _save_to_storage(self, slug: str, url: str, profile: ProfileData) -> None:
        """Persist a scraped `ProfileData` to the new `revapi.db.ProfileStorage`."""
        from revapi.db import (
            ProfileExperience, ProfileEducation, ProfileSkill,
            ProfileRecommendation, ProfileProject, ProfileHonor,
        )

        header = profile.header.model_dump() if hasattr(profile.header, "model_dump") else dict(profile.header)
        self.storage.upsert_profile(
            vanity=slug,
            canonical_url=url,
            header=header,
            about=profile.about or "",
            connection_count=None,
            follower_count=None,
            scrape_status=profile.metadata.status or "ok",
            scrape_warnings=list(profile.metadata.warnings or []),
            raw_json=profile.to_dict(),
        )
        if profile.experience:
            self.storage.replace_child_table(slug, ProfileExperience,
                                             [e.model_dump() if hasattr(e, "model_dump") else dict(e) for e in profile.experience])
        if profile.education:
            self.storage.replace_child_table(slug, ProfileEducation,
                                             [e.model_dump() if hasattr(e, "model_dump") else dict(e) for e in profile.education])
        if profile.skills:
            self.storage.replace_child_table(slug, ProfileSkill,
                                             [s.model_dump() if hasattr(s, "model_dump") else dict(s) for s in profile.skills])
        if profile.recommendations:
            self.storage.replace_child_table(slug, ProfileRecommendation,
                                             [r.model_dump() if hasattr(r, "model_dump") else dict(r) for r in profile.recommendations])
        if profile.projects:
            self.storage.replace_child_table(slug, ProfileProject,
                                             [p.model_dump() if hasattr(p, "model_dump") else dict(p) for p in profile.projects])
        if profile.honors:
            self.storage.replace_child_table(slug, ProfileHonor,
                                             [h.model_dump() if hasattr(h, "model_dump") else dict(h) for h in profile.honors])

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
            ("header", extract_header, None),
            ("about", extract_about, None),
            ("contact_info", extract_contact_info, None),
            ("profile_picture", extract_profile_picture, None),
        ]
        # Sections that are only available on the detail pages in the
        # new LinkedIn layout. We navigate to each detail page,
        # extract, and return.
        detail_page_extractors = [
            ("experience", extract_experience, "details/experience/"),
            ("education", extract_education, "details/education/"),
            ("skills", extract_skills, "details/skills/"),
            ("projects", extract_projects, "details/projects/"),
            ("honors", extract_honors, "details/honors/"),
            ("recommendations", extract_recommendations, "details/recommendations/"),
        ]

        base_url = profile.metadata.url or page.url

        for name, extractor, _ in extractors:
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

        for name, extractor, detail_path in detail_page_extractors:
            if detail_path is None or not base_url:
                continue
            try:
                start = time.time()
                detail_url = f"{base_url.rstrip('/')}/{detail_path}"
                # If we're already on this URL, don't re-navigate
                if not page.url.startswith(detail_url):
                    page.goto(detail_url, wait_until="domcontentloaded", timeout=self.config.browser.timeout)
                    page.wait_for_timeout(3000)
                    # Scroll to trigger lazy loads
                    for _ in range(3):
                        page.evaluate("window.scrollBy(0, 600)")
                        page.wait_for_timeout(700)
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

        # Return to the main profile URL
        if base_url and not page.url.startswith(base_url.rstrip('/') + '/in/'):
            try:
                page.goto(base_url, wait_until="domcontentloaded", timeout=self.config.browser.timeout)
            except Exception:
                pass

    def _failed_result(self, url: str, reason: str, error: str) -> ScrapeResult:
        slug = self._extract_slug(url)
        try:
            self.storage.upsert_profile(
                vanity=slug,
                canonical_url=url,
                header={},
                about="",
                connection_count=None,
                follower_count=None,
                scrape_status="failed",
                scrape_warnings=[f"{reason}: {error}"],
            )
        except Exception as e:
            logger.error("failed_profile_save_error", error=str(e))

        return ScrapeResult(
            success=False,
            error=error,
            failure_reason=reason,
            diagnostics={"url": url},
        )
