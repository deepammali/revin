import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import EducationItem, ProfileData

logger = logging.getLogger(__name__)


def extract_education(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    _try_jsonld_education(page, profile)

    items = _find_education_items(page, selectors)
    for item in items:
        edu = _extract_single_education(item, selectors)
        if edu and (edu.school or edu.degree):
            profile.education.append(edu)
            profile.mark_field_extracted("education")


def _find_education_items(page: Page, selectors) -> List:
    for sel in selectors.education_items:
        try:
            items = page.locator(sel).all()
            if items:
                return items
        except Exception:
            continue
    return []


def _extract_single_education(item, selectors) -> Optional[EducationItem]:
    edu = EducationItem()

    for sel in selectors.education_school:
        try:
            txt = item.locator(sel).first.inner_text().strip()
            if txt:
                edu.school = txt
                break
        except Exception:
            continue

    for sel in selectors.education_degree:
        try:
            txt = item.locator(sel).first.inner_text().strip()
            if txt:
                edu.degree = txt
                break
        except Exception:
            continue

    return edu


def _try_jsonld_education(page: Page, profile: ProfileData) -> None:
    try:
        content = page.content()
        m = re.search(r'"alumniOf"\s*:\s*\[(.*?)\]', content, re.S)
        if m and m.group(1).strip():
            blocks = re.findall(r'\{"@type"\s*:\s*"EducationalOrganization".*?\}', m.group(1), re.S)
            for block in blocks:
                school_m = re.search(r'"name"\s*:\s*"([^"]+)"', block)
                if school_m:
                    school = school_m.group(1)
                    if school and school != "None":
                        start_m = re.search(r'"startDate"\s*:\s*(\d+)', block)
                        end_m = re.search(r'"endDate"\s*:\s*(\d+)', block)
                        edu = EducationItem(
                            school=school,
                            start_date=start_m.group(1) if start_m else "",
                            end_date=end_m.group(1) if end_m else "",
                        )
                        profile.education.append(edu)
    except Exception:
        pass