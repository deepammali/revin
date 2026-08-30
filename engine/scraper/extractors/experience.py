import logging
import re
import time
from typing import List, Optional

from playwright.sync_api import Page

from ..models import ExperienceItem, ProfileData

logger = logging.getLogger(__name__)

MAX_ITEMS = 20


def extract_experience(page: Page, profile: ProfileData) -> None:
    start = time.time()

    items = _extract_from_lazycolumn(page) or _extract_from_main_section(page)

    for data in items[:MAX_ITEMS]:
        exp = ExperienceItem(
            title=data.get("title", ""),
            company=data.get("company", ""),
            location=data.get("location", ""),
            duration=data.get("duration", ""),
            description=data.get("description", ""),
            employment_type=data.get("employment_type", ""),
        )
        if exp.title or exp.company:
            profile.experience.append(exp)

    if profile.experience:
        profile.mark_field_extracted("experience")

    logger.debug(
        "experience_extracted",
        count=len(profile.experience),
        duration_ms=int((time.time() - start) * 1000),
    )


def _extract_from_lazycolumn(page: Page) -> list[dict]:
    """
    Extract from the new detail-page layout: each experience is an
    <li> inside a `[componentkey*="ExperienceDetailsSection"]` div.

    The <li> contains nested <p> elements. The actual structure is:
      - p[0]: title (e.g. "Manager-Talent Acquisition")
      - p[1]: either "Full-time" (employment type) or duration
      - p[2]: either duration or location
      - p[3]: location
      - p[4+]: description

    The company name lives in a sibling <p> above the <li>, e.g. "Uplers · Full-time".
    We don't have a clean way to associate it without walking the tree.
    For now, we leave the company blank when we can't determine it.
    """
    try:
        return page.evaluate("""() => {
            const target = document.querySelector('[componentkey*=\"ExperienceDetailsSection\"]');
            if (!target) return [];
            const lis = Array.from(target.querySelectorAll('ul > li'));
            if (lis.length === 0) return [];
            const out = [];
            for (const li of lis) {
                const ps = Array.from(li.querySelectorAll('p')).map(p => p.textContent.trim());
                if (ps.length < 2) continue;
                const title = ps[0] || '';
                let company = '';
                let employment_type = '';
                let duration = '';
                let location = '';
                let description = '';
                // Classify each remaining <p>
                for (let i = 1; i < ps.length; i++) {
                    const p = ps[i];
                    if (!p) continue;
                    // Skip empty / career-break sub-headings — those are sub-roles
                    if (p === 'Career break' || p === 'Full-time parenting' || p === 'Caregiving') continue;
                    // Employment type keywords (single word, in a known set)
                    if (/^(Full-time|Part-time|Self-employed|Internship|Contract|Apprenticeship|Freelance)$/i.test(p)) {
                        if (!employment_type) employment_type = p;
                        continue;
                    }
                    // Date pattern: has digits and a dash/en-dash/em-dash or 'Present'
                    if (duration === '' && (/-|–|—|Present/.test(p)) && /\\d/.test(p)) {
                        duration = p;
                        continue;
                    }
                    // Location: short (< 80 chars), has a comma, mixed case
                    if (location === '' && p.length < 80 && p.includes(',') && /[A-Z]/.test(p) && /[a-z]/.test(p)) {
                        location = p;
                        continue;
                    }
                    // Fallback: try to detect company with '·'
                    if (company === '' && p.includes('·')) {
                        const parts = p.split('·').map(s => s.trim());
                        company = parts[0];
                        if (!employment_type && parts.length > 1) employment_type = parts.slice(1).join(' · ');
                        continue;
                    }
                    // Anything else is description
                    description = (description + ' ' + p).trim();
                }
                if (title || company) {
                    out.push({ title, company, location, duration, description, employment_type });
                }
            }
            return out;
        }""") or []
    except Exception:
        return []


def _extract_from_main_section(page: Page) -> list[dict]:
    """
    Extract from a section with h2 "Experience" on the main profile page.
    Newer LinkedIn layouts put the items in <li> within a LazyColumn.
    """
    try:
        return page.evaluate("""() => {
            const sections = document.querySelectorAll('section');
            for (const s of sections) {
                const h2 = s.querySelector('h2');
                if (h2 && h2.textContent && h2.textContent.trim() === 'Experience') {
                    const lis = Array.from(s.querySelectorAll('li'));
                    const out = [];
                    for (const li of lis) {
                        const ps = Array.from(li.querySelectorAll('p')).map(p => p.textContent.trim());
                        if (ps.length < 2) continue;
                        const title = ps[0] || '';
                        let company = '';
                        let employment_type = '';
                        let duration = '';
                        let location = '';
                        for (let i = 1; i < ps.length; i++) {
                            const p = ps[i];
                            if (p.includes('·')) {
                                const parts = p.split('·').map(s => s.trim());
                                company = parts[0] || '';
                                employment_type = parts.slice(1).join(' · ');
                            } else if (/\\d.*-.*\\d/.test(p) || /Present/.test(p)) {
                                duration = p;
                            } else if (p.length < 100) {
                                location = p;
                            }
                        }
                        if (title || company) {
                            out.push({ title, company, location, duration, description: '', employment_type });
                        }
                    }
                    if (out.length > 0) return out;
                }
            }
            return [];
        }""") or []
    except Exception:
        return []
