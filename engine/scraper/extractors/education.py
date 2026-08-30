import logging
import re
from typing import Optional

from playwright.sync_api import Page

from ..models import EducationItem, ProfileData

logger = logging.getLogger(__name__)


def extract_education(page: Page, profile: ProfileData) -> None:
    """
    Extract education from the new LinkedIn DOM.

    Tries two paths in order:
    1. The main profile page (if it has an Education section with items)
    2. Inline structured data (`<script type="application/ld+json">` JSON-LD)

    The detail page (`/in/<v>/details/education/`) uses RSC and has the
    data only in <p> elements within a LazyColumn. We extract that
    pattern too.
    """
    items = _extract_from_lazycolumn(page) or _extract_from_main_section(page)

    for item in items:
        edu = EducationItem(
            school=item.get("school", ""),
            degree=item.get("degree", ""),
            start_date=item.get("start_date", ""),
            end_date=item.get("end_date", ""),
        )
        if edu.school or edu.degree:
            profile.education.append(edu)

    if profile.education:
        profile.mark_field_extracted("education")


def _extract_from_lazycolumn(page: Page) -> list[dict]:
    """
    Extract from the new detail-page layout: education items are
    <p> elements inside a `[componentkey*="EducationDetailsSection"]` div.
    Pattern is school (P), degree (P), optional date (P). Items end
    when the next item starts (school, followed by degree).
    """
    try:
        return page.evaluate("""() => {
            const target = document.querySelector('[componentkey*=\"EducationDetailsSection\"]');
            if (!target) return [];
            // Get all <p> elements; skip the first one (section heading)
            const ps = Array.from(target.querySelectorAll('p')).slice(1);
            if (ps.length < 2) return [];
            const out = [];
            // Walk pairs: [school, degree, optional_date, school, degree, ...]
            let i = 0;
            while (i + 1 < ps.length) {
                const school = ps[i]?.textContent?.trim() || '';
                const degree = ps[i + 1]?.textContent?.trim() || '';
                let date = '';
                // The date is optional. If the next <p> looks like a year range,
                // include it; otherwise the next <p> is a new school.
                if (i + 2 < ps.length) {
                    const candidate = ps[i + 2]?.textContent?.trim() || '';
                    // Date contains at least one digit and a dash or en-dash
                    if (/\\d/.test(candidate) && /[-–—]/.test(candidate)) {
                        date = candidate;
                        i += 3;
                    } else {
                        i += 2;
                    }
                } else {
                    i += 2;
                }
                if (school && degree) {
                    out.push({ school, degree, start_date: '', end_date: date });
                }
            }
            return out;
        }""") or []
    except Exception:
        return []


def _extract_from_main_section(page: Page) -> list[dict]:
    """
    Extract from a section with an h2 "Education" heading. Items are
    direct children of the section, each with school + degree + date
    in <p> or <span> elements.
    """
    try:
        return page.evaluate("""() => {
            const sections = document.querySelectorAll('section');
            for (const s of sections) {
                const h2 = s.querySelector('h2');
                if (h2 && h2.textContent && h2.textContent.trim() === 'Education') {
                    const ps = s.querySelectorAll('p');
                    const out = [];
                    let i = 0;
                    while (i + 1 < ps.length) {
                        const school = ps[i]?.textContent?.trim() || '';
                        const degree = ps[i + 1]?.textContent?.trim() || '';
                        let date = '';
                        if (i + 2 < ps.length) {
                            const candidate = ps[i + 2]?.textContent?.trim() || '';
                            if (/\\d/.test(candidate) && /[-–—]/.test(candidate)) {
                                date = candidate;
                                i += 3;
                            } else {
                                i += 2;
                            }
                        } else {
                            i += 2;
                        }
                        if (school && degree) {
                            out.push({ school, degree, start_date: '', end_date: date });
                        }
                    }
                    if (out.length > 0) return out;
                }
            }
            return [];
        }""") or []
    except Exception:
        return []
