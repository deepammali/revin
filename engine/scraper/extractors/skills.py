import logging
import re
from typing import List

from playwright.sync_api import Page

from ..models import ProfileData, SkillItem

logger = logging.getLogger(__name__)


def extract_skills(page: Page, profile: ProfileData) -> None:
    items = _extract_from_lazycolumn(page) or _extract_from_main_section(page)

    for name in items:
        if name and len(name) < 60:
            skill = SkillItem(name=name)
            profile.skills.append(skill)

    if profile.skills:
        profile.mark_field_extracted("skills")


def _extract_from_lazycolumn(page: Page) -> list[str]:
    """
    Skills on the detail page are in a `[componentkey*="SkillsDetailsSection"]`
    div. Each skill is in a span with class containing `_4d2a8c71`.
    """
    try:
        return page.evaluate("""() => {
            const target = document.querySelector('[componentkey*=\"SkillsDetailsSection\"]');
            if (!target) return [];
            const spans = target.querySelectorAll('span[class*=\"_4d2a8c71\"]');
            const out = [];
            for (const s of spans) {
                const t = s.textContent?.trim() || '';
                if (t && t.length > 1 && t.length < 60) {
                    out.push(t);
                }
            }
            return out;
        }""") or []
    except Exception:
        return []


def _extract_from_main_section(page: Page) -> list[str]:
    """
    Skills on the main profile page are in a section with h2 "Skills".
    Each skill name is in a span.
    """
    try:
        return page.evaluate("""() => {
            const sections = document.querySelectorAll('section');
            for (const s of sections) {
                const h2 = s.querySelector('h2');
                if (h2 && h2.textContent && h2.textContent.trim() === 'Skills') {
                    // Get all spans and find the ones that look like skill names
                    const spans = s.querySelectorAll('span');
                    const out = [];
                    const seen = new Set();
                    for (const sp of spans) {
                        const t = sp.textContent?.trim() || '';
                        // Filter: skill names are short, no special chars
                        if (t && t.length > 1 && t.length < 60 && !seen.has(t) && !t.includes('·')) {
                            // Heuristic: skill names are not too long and look like real words
                            if (/^[A-Z]/.test(t) || /[A-Za-z]{3,}/.test(t)) {
                                out.push(t);
                                seen.add(t);
                            }
                        }
                    }
                    if (out.length > 0) return out.slice(0, 50);
                }
            }
            return [];
        }""") or []
    except Exception:
        return []
