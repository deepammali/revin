"""
LinkedInScraper v2 — hybrid (API + DOM) profile scraper.

Replaces the DOM-only `_extract_all` in `scraper.py` with a per-field
strategy that tries the revapi.api client first, falls back to the
existing DOM extractors on failure, and uses the revapi.db storage
backend when configured.

This is a thin wrapper over the existing `LinkedInScraper` that swaps
out the extraction strategy. The public API (`scrape_profile(url)`)
is unchanged, so the rest of the app keeps working.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Optional

from playwright.sync_api import Page

from scraper.auth.challenges import detect_challenge
from scraper.browser import BrowserManager, ViewportDict
from scraper.config import DEFAULT_CONFIG, ScraperConfig
from scraper.human_behavior import pre_scrape_behavior
from scraper.logging_config import get_logger
from scraper.models import ProfileData, ScrapeResult

from revapi.api import VoyagerClient, QueryIdRegistry, FIELDS, fetch_field
from revapi.api.exceptions import VoyagerError


logger = get_logger("scraper.v2")


class HybridLinkedInScraper:
    """
    The new hybrid scraper.

    Uses `revapi.api.VoyagerClient` for API calls and the existing
    `engine.scraper.extractors.*` functions as DOM fallbacks. Persists
    to the revapi.db storage backend (SQLite by default, Postgres if
    configured).

    Usage:
        scraper = HybridLinkedInScraper()
        result = scraper.scrape_profile("https://www.linkedin.com/in/<v>/")
    """

    def __init__(
        self,
        cookie_file: str = "cookies.json",
        config: Optional[ScraperConfig] = None,
        storage: Any = None,                       # revapi.db.ProfileStorage or None
        query_id_registry: Any = None,             # revapi.api.QueryIdRegistry or None
        database_url: Optional[str] = None,        # if neither storage nor registry given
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

    # ---- URL helpers (unchanged from v1) ----

    def _clean_url(self, url: str) -> str:
        import re
        match = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if match:
            username = match.group(1)
            return f"https://www.linkedin.com/in/{username}/"
        return url

    def _extract_slug(self, url: str) -> str:
        import re
        match = re.search(r"linkedin\.com/in/([^/?]+)", url)
        if match:
            return match.group(1)
        return ""

    # ---- Main entry point ----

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

                pre_scrape_behavior(page)

                profile = ProfileData()
                profile.metadata.url = clean_url

                # Build the API client on top of the same context.
                client = VoyagerClient(context, page)
                self.query_id_registry.load()

                # Iterate the field map. Each field tries API first,
                # then DOM fallback. The audit log gets one row per
                # strategy attempt.
                self._extract_all(client, page, slug, profile)

                profile.metadata.duration_ms = int((time.time() - start_time) * 1000)
                profile.metadata.status = (
                    "complete" if profile.metadata.extracted_fields else "partial"
                )

                final_url = page.url
                final_title = page.title()

                try:
                    state_path = self.config.auth.storage_state_path
                    context.storage_state(path=state_path)
                except Exception as e:
                    logger.error("session_refresh_failed", error=str(e))

                context.close()

                result = ScrapeResult(
                    success=True,
                    profile=profile,
                    diagnostics={"final_url": final_url, "title": final_title},
                )

                # Persist to revapi.db storage.
                try:
                    self._save_to_db(slug, clean_url, profile)
                except Exception as e:
                    logger.error("revapi_db_save_failed", error=str(e))

                return result

        except VoyagerError as e:
            logger.error("voyager_error", error=str(e))
            return self._failed_result(clean_url, "voyager_error", str(e))
        except Exception as e:
            logger.exception("scrape_failed", error=str(e), url=clean_url)
            return self._failed_result(clean_url, "exception", str(e))

    # ---- Internals ----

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

    def _extract_all(self, client: Any, page: Any, vanity: str, profile: ProfileData) -> None:
        for strategy in FIELDS:
            start = time.time()
            endpoint_seen: Optional[str] = None
            query_id_seen: Optional[str] = None
            status: Optional[int] = None
            outcome = "ok"
            error_detail: Optional[str] = None

            try:
                fetch_field(
                    client, self.query_id_registry, page,
                    strategy, vanity, profile, refresh_403=True,
                )
            except Exception as e:
                outcome = "error"
                error_detail = str(e)

            elapsed_ms = int((time.time() - start) * 1000)
            logger.debug(
                "field_extraction_completed",
                field=strategy.name,
                duration_ms=elapsed_ms,
                outcome=outcome,
            )
            self.storage.add_audit(
                vanity=vanity,
                field=strategy.name,
                endpoint=endpoint_seen or "n/a",
                query_id=query_id_seen,
                response_status=status,
                parse_outcome=outcome,
                duration_ms=elapsed_ms,
                error_detail=error_detail,
            )

    def _save_to_db(self, vanity: str, url: str, profile: ProfileData) -> None:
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
        logger.info("profile_persisted", vanity=vanity)

    def _failed_result(self, url: str, reason: str, error: str) -> ScrapeResult:
        return ScrapeResult(
            success=False,
            error=error,
            failure_reason=reason,
            diagnostics={"url": url},
        )
