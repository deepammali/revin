import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData, Honor

logger = logging.getLogger(__name__)


def extract_honors(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    try:
        if page.locator(selectors.honors_section).count() == 0:
            _try_jsonld_honors(page, profile)
            return

        items = page.locator(".pv-honors-section__snippet__subtitle").all()
        for item in items:
            try:
                text = item.inner_text().strip()
                if text:
                    honor = Honor(title=text)
                    profile.honors.append(honor)
                    profile.mark_field_extracted("honors")
            except Exception:
                continue
    except Exception:
        pass


def _try_jsonld_honors(page: Page, profile: ProfileData) -> None:
    try:
        content = page.content()
        m = re.search(r'"awards"\s*:\s*\[(.*?)\]', content, re.S)
        if m and m.group(1).strip():
            awards = re.findall(r'"name"\s*:\s*"([^"]+)"', m.group(1))
            for award in awards:
                honor = Honor(title=award)
                profile.honors.append(honor)
                profile.mark_field_extracted("honors")
    except Exception:
        pass