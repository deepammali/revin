import logging
import re
from typing import Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import Header, ProfileData

logger = logging.getLogger(__name__)


def extract_header(page: Page, profile: ProfileData) -> None:
    header = Header()

    result = page.evaluate("""() => {
        const h2 = document.querySelector('main h2');
        if (!h2) return null;
        const section = h2.closest('section') || h2.parentElement.parentElement;
        if (!section) return null;
        const lines = section.innerText.split('\\n').map(l => l.trim()).filter(l => l && l.length < 150);
        return lines.slice(0, 12);
    }""")

    if result and len(result) >= 2:
        header.name = result[0]
        profile.mark_field_extracted("header.name")

        for line in result[1:]:
            if line in (",", "·", "Contact info") or line.startswith("Verify") or line.startswith("500+") or line.startswith("Open to") or line.startswith("Add section") or line.startswith("Enhance") or line.startswith("Resources"):
                continue
            if not header.headline:
                header.headline = line
                profile.mark_field_extracted("header.headline")
                continue
            if not header.location and ("," in line or any(c in line for c in ["Area", "Region", "City", "Country"])):
                header.location = line
                profile.mark_field_extracted("header.location")
                break
    else:
        title = page.title()
        if " | " in title:
            header.name = title.split(" | ")[0].strip()
            profile.mark_field_extracted("header.name")

    profile.header = header
