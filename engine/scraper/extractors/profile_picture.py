import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData

logger = logging.getLogger(__name__)


def extract_profile_picture(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    for selector in selectors.profile_image:
        try:
            if page.locator(selector).count() > 0:
                img = page.locator(selector).first
                src = img.get_attribute("src")
                if src and "ghost" not in src and "bgaqk7x" not in src:
                    profile.header.profile_picture_url = src
                    profile.mark_field_extracted("profile_picture")
                    return
        except Exception:
            continue

    _try_jsonld_profile_picture(page, profile)


def _try_jsonld_profile_picture(page: Page, profile: ProfileData) -> None:
    try:
        content = page.content()
        m = re.search(r'"image"\s*:\s*\{"@type"\s*:\s*"ImageObject","contentUrl"\s*:\s*"([^"]+)"', content)
        if m:
            profile.header.profile_picture_url = m.group(1)
            profile.mark_field_extracted("profile_picture")
    except Exception:
        pass