import logging
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData

logger = logging.getLogger(__name__)


def extract_about(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    about_text = _extract_section_text(page, selectors.about_section, selectors.about_see_more)
    if about_text:
        profile.about = about_text.strip()
        profile.mark_field_extracted("about")


def _extract_section_text(page: Page, section_selectors: List[str], see_more_selectors: List[str]) -> Optional[str]:
    for sel in section_selectors:
        try:
            sections = page.locator(sel).all()
            for section in sections:
                txt = section.inner_text().strip()
                if txt and len(txt) > 20:
                    _click_see_more(section, see_more_selectors)
                    return section.inner_text().strip()
        except Exception:
            continue
    return None


def _click_see_more(section, selectors: List[str]) -> None:
    for sel in selectors:
        try:
            btn = section.locator(sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click()
                section.page.wait_for_timeout(500)
                break
        except Exception:
            continue