import logging
from typing import List, Optional

from playwright.sync_api import Page

from ..config import DEFAULT_CONFIG
from ..models import ProfileData, ContactInfo

logger = logging.getLogger(__name__)


def extract_contact_info(page: Page, profile: ProfileData) -> None:
    selectors = DEFAULT_CONFIG.selectors

    contact = ContactInfo()

    try:
        if page.locator(selectors.contact_section).count() == 0:
            if page.locator("a:has-text('Contact Info')").count() > 0:
                contact.has_contact_link = True
            profile.contact_info = contact
            return

        elements = page.locator(".pv-contact-options").all()
        for element in elements:
            try:
                rows = element.locator(".pv-contact-options-row").all()
                for row in rows:
                    link = row.locator(".pv-contact-options-link").first
                    if link.count() > 0 and link.is_enabled():
                        link_type = link.get_attribute("type") or ""
                        link_text = link.inner_text().strip()
                        if "email" in link_type.lower():
                            contact.email = link_text
                        elif "phone" in link_type.lower():
                            contact.phone = link_text
                        elif "twitter" in link_type.lower():
                            contact.twitter = link_text
                        elif "website" in link_type.lower() or "url" in link_type.lower():
                            contact.website = link_text
                        elif "linkedin" in link_type.lower():
                            contact.linkedin = link_text
            except Exception:
                continue
    except Exception:
        pass

    profile.contact_info = contact
    if any([contact.email, contact.phone, contact.twitter, contact.website, contact.linkedin]):
        profile.mark_field_extracted("contact_info")