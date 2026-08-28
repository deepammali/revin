import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import Header, ProfileData

logger = logging.getLogger(__name__)


def extract_header(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors
    header = Header()

    name = _try_selectors(page, selectors.header_name, attr="inner_text")
    if name:
        header.name = name.strip()
        profile.mark_field_extracted("header.name")

    headline = _try_selectors(page, selectors.header_headline, attr="inner_text", index=0)
    if headline and headline != header.name:
        header.headline = headline.strip()
        profile.mark_field_extracted("header.headline")

    location = _extract_location(page, selectors)
    if location:
        header.location = location.strip()
        profile.mark_field_extracted("header.location")

    profile.header = header


def _try_selectors(page: Page, selectors: List[str], attr: str = "inner_text", index: int = 0) -> Optional[str]:
    for selector in selectors:
        try:
            elements = page.locator(selector).all()
            if elements:
                if attr == "inner_text":
                    return elements[index].inner_text()
                elif attr == "src":
                    return elements[index].get_attribute("src")
        except Exception:
            continue
    return None


def _extract_location(page: Page, selectors) -> Optional[str]:
    try:
        spans = page.locator("span").all()
        for span in spans:
            try:
                txt = span.inner_text().strip()
                if txt and "," in txt and len(txt) < 100:
                    if any(x in txt for x in ["India", "United States", "USA", "Canada", "UK", "London", "Bay Area"]):
                        if txt != selectors.header_name and txt != selectors.header_headline:
                            return txt
            except Exception:
                continue
    except Exception:
        pass

    content = page.content()
    for pattern in [r'"addressLocality"\s*:\s*"([^"]+)"', r'"addressCountry"\s*:\s*"([^"]+)"']:
        m = re.search(pattern, content)
        if m:
            return m.group(1)

    try:
        title = page.title()
        if " - " in title and " | " in title:
            parts = title.split(" - ")
            if len(parts) > 1:
                loc_part = parts[1].split(" | ")[0].strip()
                if loc_part:
                    return loc_part
    except Exception:
        pass

    return None