import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from playwright.sync_api import BrowserContext

if TYPE_CHECKING:
    from playwright._impl._api_structures import SetCookieParam as _SetCookieParam
else:
    try:
        from playwright._impl._api_structures import SetCookieParam as _SetCookieParam
    except ImportError:
        from playwright._impl._api_types import SetCookieParam as _SetCookieParam

logger = logging.getLogger(__name__)

CRITICAL_COOKIES = {"li_at", "JSESSIONID"}
LINKEDIN_DOMAINS = {".linkedin.com", ".www.linkedin.com", ".in.linkedin.com", ".linkedin-ei.com"}


@dataclass
class CookieValidationResult:
    valid: bool
    missing_critical: List[str]
    warnings: List[str]
    cookie_count: int
    linkedin_cookie_count: int


def normalize_cookie(cookie: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    c = cookie.copy()

    if "host" in c and "domain" not in c:
        c["domain"] = c.pop("host")

    if "isHttpOnly" in c:
        c["httpOnly"] = bool(c.pop("isHttpOnly"))
    if "isSecure" in c:
        c["secure"] = bool(c.pop("isSecure"))

    if "expiry" in c and c["expiry"] and c["expiry"] > 1e12:
        c["expiry"] = c["expiry"] / 1000

    if "sameSite" in c and c["sameSite"] not in ["None", "Lax", "Strict"]:
        try:
            val = int(c["sameSite"])
            if val == 0:
                c["sameSite"] = "None"
            elif val == 1:
                c["sameSite"] = "Lax"
            elif val == 256:
                c["sameSite"] = "Strict"
            else:
                c.pop("sameSite", None)
        except (ValueError, TypeError):
            c.pop("sameSite", None)

    if "url" in c:
        return c
    elif "domain" in c and "path" in c:
        if not c["domain"]:
            return None
        return c
    else:
        logger.warning(f"Invalid cookie {c.get('name', '?')} missing domain/url - skipping")
        return None


def filter_linkedin_cookies(cookies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    linkedin_cookies = []
    for c in cookies:
        domain = c.get("domain", "").lower()
        if any(d in domain for d in LINKEDIN_DOMAINS):
            linkedin_cookies.append(c)
    return linkedin_cookies


def validate_cookies(cookies: List[Dict[str, Any]]) -> CookieValidationResult:
    warnings = []
    missing_critical = []

    linkedin_cookies = filter_linkedin_cookies(cookies)
    cookie_names = {c.get("name") for c in linkedin_cookies}

    for critical in CRITICAL_COOKIES:
        if critical not in cookie_names:
            missing_critical.append(critical)
            warnings.append(f"Missing critical cookie: {critical}")

    if not linkedin_cookies:
        warnings.append("No LinkedIn cookies found")

    valid = len(missing_critical) == 0

    return CookieValidationResult(
        valid=valid,
        missing_critical=missing_critical,
        warnings=warnings,
        cookie_count=len(cookies),
        linkedin_cookie_count=len(linkedin_cookies),
    )


def load_cookies(cookie_file: str) -> List[Dict[str, Any]]:
    path = Path(cookie_file)
    if not path.exists():
        logger.warning(f"Cookie file not found: {cookie_file}")
        return []

    try:
        with open(path, "r") as f:
            raw_cookies = json.load(f)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse cookie file: {e}")
        return []

    normalized = []
    for c in raw_cookies:
        normalized_c = normalize_cookie(c)
        if normalized_c:
            normalized.append(normalized_c)

    logger.info(f"Loaded {len(normalized)} valid cookies from {cookie_file}")
    return normalized


def _to_set_cookie_param(cookie: Dict[str, Any]) -> "_SetCookieParam":
    return _SetCookieParam(
        name=cookie["name"],
        value=cookie["value"],
        domain=cookie.get("domain"),
        path=cookie.get("path", "/"),
        expires=cookie.get("expiry"),
        httpOnly=cookie.get("httpOnly"),
        secure=cookie.get("secure"),
        sameSite=cookie.get("sameSite"),
    )


def add_cookies_to_context(context: BrowserContext, cookies: List[Dict[str, Any]]) -> None:
    linkedin_cookies = filter_linkedin_cookies(cookies)
    if not linkedin_cookies:
        logger.warning("No LinkedIn cookies to add to context")
        return

    try:
        cookie_params = [_to_set_cookie_param(c) for c in linkedin_cookies]
        context.add_cookies(cookie_params)
        logger.info(f"Added {len(cookie_params)} LinkedIn cookies to browser context")
    except Exception as e:
        logger.error(f"Failed to add cookies to context: {e}")
        raise


def save_storage_state(context: BrowserContext, path: str) -> None:
    try:
        context.storage_state(path=path)
        logger.info(f"Saved storage state to {path}")
    except Exception as e:
        logger.error(f"Failed to save storage state: {e}")
        raise