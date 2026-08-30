import logging
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData

logger = logging.getLogger(__name__)


def extract_about(page: Page, profile: ProfileData) -> None:
    about_text = _extract_about_text(page)
    if about_text:
        profile.about = about_text.strip()
        profile.mark_field_extracted("about")


def _extract_about_text(page: Page) -> Optional[str]:
    """
    Find the About section in the new LinkedIn layout.

    The new layout uses a `<section>` with an `<h2>About</h2>` heading.
    The about text is the section's innerText with the heading stripped.
    """
    about_text = page.evaluate("""() => {
        const sections = document.querySelectorAll('section');
        for (const s of sections) {
            const h2 = s.querySelector('h2');
            if (h2 && h2.textContent && h2.textContent.trim() === 'About') {
                // The first <p> in the section often has the actual about text,
                // but if not, fall back to the full section text minus the heading.
                const ps = s.querySelectorAll('p');
                if (ps.length > 0) {
                    return ps[0].textContent.trim();
                }
                // Fall back to all text minus the h2.
                const clone = s.cloneNode(true);
                const h2clone = clone.querySelector('h2');
                if (h2clone) h2clone.remove();
                return clone.textContent.trim();
            }
        }
        return null;
    }""")
    return about_text
