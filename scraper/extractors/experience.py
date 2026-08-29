import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ExperienceItem, ProfileData

logger = logging.getLogger(__name__)


def extract_experience(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    # Click experience section to expand lazy-loaded content
    _click_experience_section(page)

    items = _find_experience_items(page, selectors)
    if not items:
        _try_jsonld_experience(page, profile)
        return

    for item in items:
        exp = _extract_single_experience(item, selectors)
        if exp and (exp.title or exp.company):
            profile.experience.append(exp)
            profile.mark_field_extracted("experience")


def _click_experience_section(page: Page) -> None:
    """Click experience section anchor to expand lazy-loaded content."""
    try:
        # Try componentkey-based selector first (most reliable)
        anchor = page.locator('[componentkey*="profileCardsExperience"]').first
        if anchor.count() > 0 and anchor.is_visible():
            anchor.click()
            page.wait_for_timeout(2000)
            logger.debug("experience_section_expanded", selector="componentkey")
            return
    except Exception:
        pass

    try:
        # Fallback: ID-based selector
        anchor = page.locator('[id*="profileCardsExperience"]').first
        if anchor.count() > 0 and anchor.is_visible():
            anchor.click()
            page.wait_for_timeout(2000)
            logger.debug("experience_section_expanded", selector="id")
            return
    except Exception:
        pass

    logger.debug("experience_section_not_found_or_not_visible")


def _find_experience_items(page: Page, selectors) -> List:
    for sel in selectors.experience_items:
        try:
            items = page.locator(sel).all()
            if items:
                return items
        except Exception:
            continue
    return []


def _extract_single_experience(item, selectors) -> Optional[ExperienceItem]:
    exp = ExperienceItem()

    for sel in selectors.experience_title:
        try:
            txt = item.locator(sel).first.inner_text().strip()
            if txt:
                exp.title = txt
                break
        except Exception:
            continue

    for sel in selectors.experience_company:
        try:
            txt = item.locator(sel).first.inner_text().strip()
            if txt:
                # Split by "·" to separate company from employment type
                parts = [p.strip() for p in txt.split("·")]
                exp.company = parts[0] if parts else txt
                if len(parts) > 1:
                    exp.employment_type = parts[1]
                break
        except Exception:
            continue

    for sel in selectors.experience_description:
        try:
            txt = item.locator(sel).first.inner_text().strip()
            if txt:
                exp.description = txt
                break
        except Exception:
            continue

    _click_see_more(item, selectors.experience_see_more)

    return exp


def _click_see_more(item, selectors: List[str]) -> None:
    for sel in selectors:
        try:
            btn = item.locator(sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click()
                item.page.wait_for_timeout(300)
                break
        except Exception:
            continue


def _try_jsonld_experience(page: Page, profile: ProfileData) -> None:
    try:
        content = page.content()
        m = re.search(r'"worksFor"\s*:\s*\[(.*?)\]', content, re.S)
        if m and m.group(1).strip():
            blocks = re.findall(r'\{"@type"\s*:\s*"Organization".*?\}', m.group(1), re.S)
            for block in blocks:
                name_m = re.search(r'"name"\s*:\s*"([^"]+)"', block)
                if name_m:
                    exp = ExperienceItem(company=name_m.group(1))
                    profile.experience.append(exp)
    except Exception:
        pass