import logging
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData, Recommendation

logger = logging.getLogger(__name__)


def extract_recommendations(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    try:
        if page.locator(selectors.recommendations_section).count() == 0:
            return

        sections = page.locator(".pv-recommendations-section__snippet").all()
        for section in sections:
            try:
                text = section.locator(".pv-recommendations-section__snippet__text").first.inner_text().strip()
                if text:
                    rec = Recommendation(text=text)
                    profile.recommendations.append(rec)
                    profile.mark_field_extracted("recommendations")
            except Exception:
                continue
    except Exception:
        pass