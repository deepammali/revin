import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData, SkillItem

logger = logging.getLogger(__name__)


def extract_skills(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    _try_jsonld_skills(page, profile)

    items = _find_skill_items(page, selectors)
    for item in items:
        try:
            txt = item.inner_text().strip()
            if txt and len(txt) < 50:
                skill = SkillItem(name=txt)
                profile.skills.append(skill)
                profile.mark_field_extracted("skills")
        except Exception:
            continue


def _find_skill_items(page: Page, selectors) -> List:
    for sel in selectors.skills_items:
        try:
            items = page.locator(sel).all()
            if items:
                return items
        except Exception:
            continue
    return []


def _try_jsonld_skills(page: Page, profile: ProfileData) -> None:
    try:
        content = page.content()
        m = re.search(r'"knowsLanguage"\s*:\s*\[(.*?)\]', content, re.S)
        if m and m.group(1).strip():
            langs = re.findall(r'"name"\s*:\s*"([^"]+)"', m.group(1))
            for lang in langs:
                skill = SkillItem(name=lang)
                profile.skills.append(skill)
                profile.mark_field_extracted("skills")
    except Exception:
        pass