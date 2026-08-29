from dataclasses import dataclass
from typing import Literal, Optional

from playwright.sync_api import Page

from scraper.logging_config import get_logger

logger = get_logger("auth.challenges")

ChallengeType = Literal["captcha", "checkpoint", "rate_limit", "suspicious_activity", "authwall"]

CHALLENGE_PATTERNS = {
    "captcha": [
        "captcha",
        "recaptcha",
        "hcaptcha",
        "verify you are human",
    ],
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
    "authwall": [
        "authwall",
    ],
}


@dataclass
class Challenge:
    type: ChallengeType
    url: str
    title: str
    details: str


def detect_challenge(page: Page) -> Optional[Challenge]:
    url = page.url.lower()
    title = page.title().lower()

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
