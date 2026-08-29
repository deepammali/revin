import logging
import re
import time
from typing import List, Optional

from playwright.sync_api import Page, TimeoutError as PWTimeoutError

from ..config import DEFAULT_CONFIG
from ..models import ExperienceItem, ProfileData

logger = logging.getLogger(__name__)

MAX_ITEMS = 20


def extract_experience(page: Page, profile: ProfileData) -> None:
    start = time.time()

    _click_experience_section(page)

    items_data = page.evaluate("""() => {
        const links = document.querySelectorAll('a[href*="/edit/forms/position/"]');
        const results = [];
        for (const link of Array.from(links).slice(0, 20)) {
            const ps = link.querySelectorAll('p');
            const texts = Array.from(ps).map(p => p.textContent.trim()).filter(t => t);
            results.push({
                title: texts[0] || '',
                company: texts[1] || '',
                duration: texts[2] || '',
                location: texts[3] || '',
                description: ''
            });
        }
        return results;
    }""")

    if not items_data:
        _try_jsonld_experience(page, profile)
        logger.debug("experience_extracted", count=0, duration_ms=int((time.time()-start)*1000))
        return

    for data in items_data[:MAX_ITEMS]:
        exp = ExperienceItem()
        exp.title = data.get("title", "")
        raw_company = data.get("company", "")
        parts = [p.strip() for p in raw_company.split("·")]
        exp.company = parts[0] if parts else raw_company
        if len(parts) > 1:
            exp.employment_type = parts[1]
        exp.duration = data.get("duration", "")
        exp.location = data.get("location", "")
        exp.description = data.get("description", "")

        if exp.title or exp.company:
            profile.experience.append(exp)
            profile.mark_field_extracted("experience")

    logger.debug("experience_extracted", count=len(profile.experience), duration_ms=int((time.time()-start)*1000))


def _click_experience_section(page: Page) -> None:
    try:
        anchor = page.locator('[componentkey*="profileCardsExperience"]').first
        if anchor.count() > 0 and anchor.is_visible():
            anchor.click()
            page.wait_for_timeout(1500)
            return
    except Exception:
        pass
    try:
        anchor = page.locator('[id*="profileCardsExperience"]').first
        if anchor.count() > 0 and anchor.is_visible():
            anchor.click()
            page.wait_for_timeout(1500)
            return
    except Exception:
        pass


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
