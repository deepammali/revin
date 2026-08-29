import logging
import re
import time
from typing import List, Optional

from playwright.sync_api import Page, TimeoutError as PWTimeoutError

from ..config import DEFAULT_CONFIG
from ..models import ExperienceItem, ProfileData

logger = logging.getLogger(__name__)

SELECTOR_TIMEOUT = 3000  # 3s max per selector
MAX_ITEMS = 20  # Limit items processed


def extract_experience(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors
    start = time.time()

    _click_experience_section(page)

    items = _find_experience_items(page, selectors)
    if not items:
        _try_jsonld_experience(page, profile)
        logger.debug("experience_extracted", count=0, duration_ms=int((time.time()-start)*1000))
        return

    items = items[:MAX_ITEMS]
    for item in items:
        exp = _extract_single_experience(item, selectors)
        if exp and (exp.title or exp.company):
            profile.experience.append(exp)
            profile.mark_field_extracted("experience")

    logger.debug("experience_extracted", count=len(profile.experience), duration_ms=int((time.time()-start)*1000))


def _click_experience_section(page: Page) -> None:
    try:
        anchor = page.locator('[componentkey*="profileCardsExperience"]').first
        if anchor.count() > 0 and anchor.is_visible():
            anchor.click()
            page.wait_for_timeout(1500)
            logger.debug("experience_section_expanded")
            return
    except Exception:
        pass
    try:
        anchor = page.locator('[id*="profileCardsExperience"]').first
        if anchor.count() > 0 and anchor.is_visible():
            anchor.click()
            page.wait_for_timeout(1500)
            logger.debug("experience_section_expanded")
            return
    except Exception:
        pass


def _find_experience_items(page: Page, selectors) -> List:
    for sel in selectors.experience_items:
        try:
            items = page.locator(sel).all()
            if items:
                logger.debug("experience_items_found", selector=sel, count=len(items))
                return items
        except PWTimeoutError:
            continue
        except Exception:
            continue
    return []


def _extract_single_experience(item, selectors) -> Optional[ExperienceItem]:
    exp = ExperienceItem()

    for sel in selectors.experience_title:
        try:
            txt = item.locator(sel).first.inner_text(timeout=SELECTOR_TIMEOUT).strip()
            if txt:
                exp.title = txt
                break
        except Exception:
            continue

    for sel in selectors.experience_company:
        try:
            txt = item.locator(sel).first.inner_text(timeout=SELECTOR_TIMEOUT).strip()
            if txt:
                parts = [p.strip() for p in txt.split("·")]
                exp.company = parts[0] if parts else txt
                if len(parts) > 1:
                    exp.employment_type = parts[1]
                break
        except Exception:
            continue

    for sel in selectors.experience_description:
        try:
            txt = item.locator(sel).first.inner_text(timeout=SELECTOR_TIMEOUT).strip()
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
                item.page.wait_for_timeout(200)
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