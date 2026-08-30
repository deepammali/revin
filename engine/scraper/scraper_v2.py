"""
LinkedInScraper v2 — capture-based profile scraper.

Approach: instead of trying to call specific Voyager/SDUI endpoints
ourselves (which is brittle and breaks on every LinkedIn redesign),
we drive a real headless browser through a profile visit and
intercept every HTTP response. The browser does the data-fetching
work; we observe what comes back and extract structured fields from
the response bodies using regex/JSON-walk extractors in
`revapi.extractor`.

This is "reversing LinkedIn APIs" in the practical sense: we
understand the wire format well enough to extract the data without
depending on the rendered DOM.

Public API (`scrape_profile(url)`) is unchanged. ProfileData and
ScrapeResult shapes are unchanged. The 11 fields LinkedIn exposes are
all populated by the extractors, with regex as primary and SLM as
fallback (see `revapi.slm`).
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Optional

from playwright.sync_api import Page

from scraper.auth.challenges import detect_challenge
from scraper.browser import BrowserManager, ViewportDict
from scraper.config import DEFAULT_CONFIG, ScraperConfig
from scraper.logging_config import get_logger
from scraper.models import ProfileData, ScrapeResult

from revapi.api import QueryIdRegistry
from revapi.capture import Captures, attach_capture_handlers, scroll_to_load
from revapi.extractor import extract_profile_data


logger = get_logger("scraper.v2")


# Detail-page URLs to navigate to during capture, in order. Each one
# triggers a SDUI RSC pagination request that has the section data.
_DETAIL_PATHS = (
    "details/experience/",
    "details/education/",
    "details/skills/",
    "details/projects/",
    "details/honors/",
    "details/languages/",
    "details/certifications/",
    "details/featured/",
    "details/recommendations/",
    "details/activities/recent/",
)


class HybridLinkedInScraper:
    """
    The capture-based scraper.

    Workflow:
      1. Open the profile URL in headless Playwright.
      2. Hook page.on("response") and store every JSON/RSC body >= 1KB.
      3. Wait for the page to fully hydrate, scroll to trigger lazy loads.
      4. Visit each /details/<section>/ page to capture section data.
      5. Run the regex extractors on the captured bodies.
      6. Persist to revapi.db storage.

    Usage:
        scraper = HybridLinkedInScraper()
        result = scraper.scrape_profile("https://www.linkedin.com/in/<v>/")
    """

    def __init__(
        self,
        cookie_file: str = "cookies.json",
        config: Optional[ScraperConfig] = None,
        storage: Any = None,
        query_id_registry: Any = None,
        database_url: Optional[str] = None,
        slm_client: Any = None,
    ) -> None:
        self.config = config or DEFAULT_CONFIG
        self.browser_manager = BrowserManager(self.config.browser)

        if storage is None or query_id_registry is None:
            from revapi.db import make_storage
            url = database_url or "sqlite:///data/profiles.db"
            storage = storage or make_storage(url)
            if query_id_registry is None:
                db_qid_reg = storage.make_query_id_registry()
                query_id_registry = QueryIdRegistry(db_qid_reg)
        self.storage = storage
        self.query_id_registry = query_id_registry
        self.slm_client = slm_client

    def _clean_url(self, url: str) -> str:
        m = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if m:
            return f"https://www.linkedin.com/in/{m.group(1)}/"
        return url

    def _extract_slug(self, url: str) -> str:
        m = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if m:
            return m.group(1)
        return ""

    def scrape_profile(self, url: str) -> ScrapeResult:
        clean_url = self._clean_url(url)
        slug = self._extract_slug(clean_url)
        start_time = time.time()
        logger.info("scrape_started", url=clean_url, slug=slug)

        try:
            with self.browser_manager as bm:
                context = self._build_context(bm)
                page = context.new_page()

                if not self._navigate_to_profile(page, clean_url):
                    context.close()
                    return self._failed_result(clean_url, "navigation_failed", "Failed to load profile")

                challenge = detect_challenge(page)
                if challenge:
                    context.close()
                    return self._failed_result(clean_url, challenge.type,
                                                f"Challenge detected: {challenge.type}")

                # Capture all responses
                captures = Captures(vanity=slug)
                attach_capture_handlers(page, captures)

                # Trigger lazy loads on the main page
                scroll_to_load(page)

                # Visit each detail page to capture section data
                base = clean_url.rstrip("/")
                for path in _DETAIL_PATHS:
                    try:
                        page.goto(f"{base}/{path}", wait_until="domcontentloaded",
                                  timeout=self.config.browser.timeout)
                        page.wait_for_timeout(2500)
                        scroll_to_load(page, max_scrolls=2)
                    except Exception as e:
                        logger.warning("detail_page_failed", path=path, error=str(e))

                # Return to the main profile
                try:
                    page.goto(clean_url, wait_until="domcontentloaded",
                              timeout=self.config.browser.timeout)
                    page.wait_for_timeout(2000)
                except Exception:
                    pass

                # Run extractors
                profile = extract_profile_data(captures, slm_client=self.slm_client)
                profile.metadata.url = clean_url
                profile.metadata.duration_ms = int((time.time() - start_time) * 1000)
                profile.metadata.status = (
                    "complete" if profile.metadata.extracted_fields
                    or profile.about
                    or profile.header.name
                    else "partial"
                )

                # Persist
                try:
                    self._save_to_db(slug, clean_url, profile, captures)
                except Exception as e:
                    logger.error("db_save_failed", error=str(e))

                # Refresh storage state
                try:
                    state_path = self.config.auth.storage_state_path
                    context.storage_state(path=state_path)
                except Exception:
                    pass

                context.close()

                return ScrapeResult(
                    success=True,
                    profile=profile,
                    diagnostics={"captures": len(captures.by_endpoint)},
                )

        except Exception as e:
            logger.exception("scrape_failed", error=str(e), url=clean_url)
            return self._failed_result(clean_url, "exception", str(e))

    def _build_context(self, bm: BrowserManager) -> Any:
        storage_state_path = Path(self.config.auth.storage_state_path)
        if storage_state_path.exists():
            return bm._browser.new_context(
                storage_state=str(storage_state_path),
                user_agent=self.config.browser.user_agent,
                viewport=ViewportDict(
                    width=self.config.browser.viewport["width"],
                    height=self.config.browser.viewport["height"],
                ),
                locale=self.config.browser.locale,
                timezone_id=self.config.browser.timezone_id,
            )
        return bm.create_context()

    def _navigate_to_profile(self, page: Page, url: str) -> bool:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=self.config.browser.timeout)
            page.wait_for_timeout(3000)
            return True
        except Exception as e:
            logger.error("navigation_failed", url=url, error=str(e))
            return False

    def _save_to_db(self, vanity: str, url: str, profile: ProfileData,
                    captures: Captures) -> None:
        from revapi.db import (
            ProfileExperience, ProfileEducation, ProfileSkill,
            ProfileProject, ProfileHonor, ProfileRecommendation,
        )

        self.storage.upsert_profile(
            vanity=vanity,
            canonical_url=url,
            header=profile.header.model_dump(),
            about=profile.about,
            connection_count=getattr(profile.header, "connection_count", None),
            follower_count=getattr(profile.header, "follower_count", None),
            scrape_status=profile.metadata.status,
            scrape_warnings=profile.metadata.warnings,
            raw_json=profile.to_dict(),
        )
        if profile.experience:
            self.storage.replace_child_table(vanity, ProfileExperience,
                                             [e.model_dump() for e in profile.experience])
        if profile.education:
            self.storage.replace_child_table(vanity, ProfileEducation,
                                             [e.model_dump() for e in profile.education])
        if profile.skills:
            self.storage.replace_child_table(vanity, ProfileSkill,
                                             [s.model_dump() for s in profile.skills])
        if profile.honors:
            self.storage.replace_child_table(vanity, ProfileHonor,
                                             [h.model_dump() for h in profile.honors])
        if profile.projects:
            self.storage.replace_child_table(vanity, ProfileProject,
                                             [p.model_dump() for p in profile.projects])
        if profile.recommendations:
            self.storage.replace_child_table(vanity, ProfileRecommendation,
                                             [r.model_dump() for r in profile.recommendations])
        self.storage.save_raw_response(vanity, profile.to_dict())
        logger.info("profile_persisted", vanity=vanity,
                    captures=len(captures.by_endpoint),
                    extracted_fields=profile.metadata.extracted_fields)

    def _failed_result(self, url: str, reason: str, error: str) -> ScrapeResult:
        return ScrapeResult(
            success=False,
            error=error,
            failure_reason=reason,
            diagnostics={"url": url},
        )
