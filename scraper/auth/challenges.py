from dataclasses import dataclass
from typing import Literal, Optional

from playwright.sync_api import Page

from scraper.logging_config import get_logger

logger = get_logger("auth.challenges")

ChallengeType = Literal["captcha", "checkpoint", "rate_limit", "suspicious_activity", "authwall"]

CHALLENGE_PATTERNS = {
    "checkpoint": [
        "checkpoint",
        "verify your identity",
        "security check",
        "recognize this device",
        "unusual activity",
    ],
    "rate_limit": [
        "too many requests",
        "rate limit",
        "try again later",
    ],
    "suspicious_activity": [
        "suspicious activity",
        "verify your account",
        "unusual login",
    ],
}

AUTHWALL_SELECTORS = [
    ".authwall",
    "#login",
    "form[name='login']",
    "input[name='session_key']",
    "input[name='session_password']",
]


@dataclass
class Challenge:
    type: ChallengeType
    url: str
    title: str
    details: str


def _is_authwall(page: Page, url: str, title: str) -> bool:
    if "authwall" in url:
        return True
    if "login" in url and "linkedin.com" in url and "/login" != url.rstrip("/").split("linkedin.com")[-1]:
        return True
    if "sign" in title and ("linkedin" in title or "up" in title) and "login" not in url:
        return True

    for selector in AUTHWALL_SELECTORS:
        try:
            if page.locator(selector).count() > 0:
                return True
        except Exception:
            continue

    return False


def _has_captcha_widget(page: Page) -> bool:
    captcha_selectors = [
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        ".g-recaptcha",
        "#captcha",
        "[data-testid='captcha']",
        "iframe[title*='reCAPTCHA']",
        "iframe[title*='captcha']",
    ]
    for sel in captcha_selectors:
        try:
            if page.locator(sel).count() > 0:
                return True
        except Exception:
            continue
    return False


def detect_challenge(page: Page) -> Optional[Challenge]:
    url = page.url.lower()
    title = page.title().lower()

    if _is_authwall(page, url, title):
        logger.warning(
            "challenge_detected",
            type="authwall",
            url=page.url,
            title=page.title(),
        )
        return Challenge(
            type="authwall",
            url=page.url,
            title=page.title(),
            details="LinkedIn authwall - login required",
        )

    # Check checkpoint BEFORE captcha widget (checkpoint pages may have iframe)
    if "checkpoint" in url or "challenge" in url:
        # Determine checkpoint type from page content
        try:
            body = page.content().lower()[:20000]
        except Exception:
            body = ""
        text = f"{url} {title} {body}"
        
        if any(p in text for p in ["verify your identity", "recognize this device", "unusual activity", "security check"]):
            ctype = "checkpoint"
        elif any(p in text for p in ["suspicious activity", "verify your account", "unusual login"]):
            ctype = "suspicious_activity"
        elif any(p in text for p in ["too many requests", "rate limit", "try again later"]):
            ctype = "rate_limit"
        else:
            ctype = "checkpoint"
        
        logger.warning(
            "challenge_detected",
            type=ctype,
            url=page.url,
            title=page.title(),
        )
        return Challenge(
            type=ctype,
            url=page.url,
            title=page.title(),
            details=f"LinkedIn {ctype} challenge",
        )

    if _has_captcha_widget(page):
        logger.warning(
            "challenge_detected",
            type="captcha",
            url=page.url,
            title=page.title(),
        )
        return Challenge(
            type="captcha",
            url=page.url,
            title=page.title(),
            details="CAPTCHA widget detected",
        )

    try:
        body = page.content().lower()[:50000]
    except Exception:
        body = ""

    text = f"{url} {title} {body}"

    for challenge_type, patterns in CHALLENGE_PATTERNS.items():
        for pattern in patterns:
            if pattern in text:
                logger.warning(
                    "challenge_detected",
                    type=challenge_type,
                    pattern=pattern,
                    url=page.url,
                    title=page.title(),
                )
                return Challenge(
                    type=challenge_type,
                    url=page.url,
                    title=page.title(),
                    details=f"Matched pattern: {pattern}",
                )

    return None
