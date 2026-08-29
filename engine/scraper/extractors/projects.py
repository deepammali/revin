import logging
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData, Project

logger = logging.getLogger(__name__)


def extract_projects(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    try:
        if page.locator(selectors.projects_section).count() == 0:
            return

        sections = page.locator(".tasks-panels-section__snippet__text").all()
        for section in sections:
            try:
                if section.is_visible():
                    txt = section.inner_text().strip()
                    if txt:
                        proj = Project(description=txt)
                        profile.projects.append(proj)
                        profile.mark_field_extracted("projects")
            except Exception:
                continue
    except Exception:
        pass