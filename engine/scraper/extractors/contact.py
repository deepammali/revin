import logging
import re
from typing import List, Optional

from playwright.sync_api import Page

from ..models import ProfileData, ContactInfo

logger = logging.getLogger(__name__)


def extract_contact_info(page: Page, profile: ProfileData) -> None:
    contact = ContactInfo()

    # Look for a "Contact info" link in the top card
    try:
        contact_link = page.locator('a[href*="overlay/contact-info"], a:has-text("Contact info")').first
        if contact_link.count() > 0:
            contact.has_contact_link = True
    except Exception:
        pass

    # Try the modern selectors for inline contact info
    try:
        info = page.evaluate("""() => {
            const out = { email: '', phone: '', twitter: '', website: '', linkedin: '' };
            // Look for any anchor with mailto: or tel:
            const mailto = document.querySelector('a[href^="mailto:"]');
            if (mailto) out.email = mailto.href.replace('mailto:', '');
            const tel = document.querySelector('a[href^="tel:"]');
            if (tel) out.phone = tel.textContent.trim();
            // Twitter handle
            const tw = document.querySelector('a[href*="twitter.com/"], a[href*="x.com/"]');
            if (tw) out.twitter = tw.href;
            // LinkedIn profile URL (vanity)
            const vanityMatch = window.location.pathname.match(/\\/in\\/([^\\/]+)/);
            if (vanityMatch) {
                out.linkedin = 'https://www.linkedin.com/in/' + vanityMatch[1];
            }
            // Website — any external link in the top card area
            const topCard = document.querySelector('section')?.parentElement;
            if (topCard) {
                const links = topCard.querySelectorAll('a[href^="http"]');
                for (const l of links) {
                    const h = l.href;
                    if (!h.includes('linkedin.com') && !h.includes('licdn.com') && !out.website) {
                        out.website = h;
                    }
                }
            }
            return out;
        }""")
        if info:
            contact.email = info.get("email", "") or contact.email
            contact.phone = info.get("phone", "") or contact.phone
            contact.twitter = info.get("twitter", "") or contact.twitter
            contact.website = info.get("website", "") or contact.website
            contact.linkedin = info.get("linkedin", "") or contact.linkedin
    except Exception:
        pass

    profile.contact_info = contact
    if any([contact.email, contact.phone, contact.twitter, contact.website, contact.linkedin, contact.has_contact_link]):
        profile.mark_field_extracted("contact_info")
