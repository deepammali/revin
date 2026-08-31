"""
LinkedIn authentication helpers.

The user provides credentials via .env:
    LINKEDIN_EMAIL=...
    LINKEDIN_PASSWORD=...
    LINKEDIN_TOTP_SECRET=...   # optional, for 2FA accounts

Calling `login_and_save_state(storage_state_path="storage_state.json")`
opens LinkedIn in Playwright, fills in the form, handles 2FA if
configured, waits for the post-login redirect, and saves the storage
state. After that, `LinkedInBrowser.fetch()` works normally.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Optional

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright


_LOGIN_URLS = (
    "https://www.linkedin.com/uas/login",  # the actual login form
    "https://www.linkedin.com/login",       # redirects to the above
)
_LOGGED_IN_PATTERNS = (
    "https://www.linkedin.com/feed",
    "https://www.linkedin.com/checkpoint",
)
_2FA_INPUT_NAME = "pin"
_2FA_URL_PATTERN = re.compile(
    r"https://www\.linkedin\.com/checkpoint/challenge/[^/]+", re.IGNORECASE
)


def _load_creds() -> tuple[str, str, Optional[str]]:
    """Read LINKEDIN_EMAIL / LINKEDIN_PASSWORD / LINKEDIN_TOTP_SECRET from .env."""
    from dotenv import load_dotenv
    load_dotenv()
    email = os.environ.get("LINKEDIN_EMAIL", "").strip()
    password = os.environ.get("LINKEDIN_PASSWORD", "")
    totp_secret = os.environ.get("LINKEDIN_TOTP_SECRET", "").strip() or None
    if not email or not password:
        raise ValueError(
            "LINKEDIN_EMAIL and LINKEDIN_PASSWORD must be set in .env"
        )
    return email, password, totp_secret


def _fill_visible(page: Page, selector: str, value: str, timeout_ms: int = 15000) -> bool:
    """Wait for the element to be visible, then type into it.
    Returns True on success, False if not found/visible in time.
    """
    try:
        el = page.locator(selector).first
        el.wait_for(state="visible", timeout=timeout_ms)
        el.fill("")
        el.fill(value)
        return True
    except Exception:
        return False


def _wait_for_url_change(page: Page, timeout_ms: int = 15000) -> bool:
    """Wait for the URL to become a logged-in page or a checkpoint."""
    start = time.time()
    while time.time() - start < timeout_ms / 1000:
        url = page.url
        if any(p in url for p in _LOGGED_IN_PATTERNS):
            return True
        if "authwall" in url:
            return False
        time.sleep(0.5)
    return False


def _generate_totp(secret: str) -> str:
    """Generate a TOTP code from a base32 secret. Optional dependency."""
    try:
        import pyotp
    except ImportError as e:
        raise RuntimeError(
            "LINKEDIN_TOTP_SECRET is set but pyotp is not installed. "
            "Install with: pip install pyotp"
        ) from e
    return pyotp.TOTP(secret).now()


def _handle_2fa(page: Page, totp_secret: Optional[str], timeout_ms: int = 15000) -> bool:
    """If a 2FA challenge page appears, fill the code and submit."""
    if not _2FA_URL_PATTERN.search(page.url):
        return True
    if not page.locator(f'input[name="{_2FA_INPUT_NAME}"]').count():
        return True
    if not totp_secret:
        print("[login] 2FA challenge detected. Enter the code in the browser window...")
        try:
            page.wait_for_function(
                f'document.querySelector(\'input[name="{_2FA_INPUT_NAME}"]\') && '
                f'document.querySelector(\'input[name="{_2FA_INPUT_NAME}"]\').value.length >= 6',
                timeout=timeout_ms,
            )
        except Exception:
            return False
    else:
        code = _generate_totp(totp_secret)
        _fill_visible(page, f'input[name="{_2FA_INPUT_NAME}"]', code)
    submit = page.locator('button[type="submit"]').first
    if submit.count():
        submit.click()
    return _wait_for_url_change(page, timeout_ms=timeout_ms)


def _wait_for_form(page: Page, timeout_ms: int = 30000) -> bool:
    """Wait for the login form to be present and visible.
    The modern LinkedIn SPA uses inputs with no name attribute (the
    name is set by JS after hydration). We wait for a visible
    type=email input, which is the actual form the user types into.
    """
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except Exception:
        pass
    start = time.time()
    while time.time() - start < timeout_ms / 1000:
        # Legacy form fields
        if page.locator('input[name="session_key"]').count() > 0:
            return True
        if page.locator('input#username').count() > 0:
            return True
        # Modern SPA form: visible type=email input
        try:
            visible_emails = page.locator('input[type="email"]:visible')
            if visible_emails.count() > 0:
                return True
        except Exception:
            pass
        try:
            visible_passwords = page.locator('input[type="password"]:visible')
            if visible_passwords.count() > 0:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def login_and_save_state(
    storage_state_path: str = "storage_state.json",
    headless: bool = False,
    timeout_ms: int = 60000,
) -> bool:
    """Log into LinkedIn using .env credentials, then save the storage state."""
    email, password, totp_secret = _load_creds()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 800},
            locale="en-US",
            timezone_id="America/Los_Angeles",
        )
        page = context.new_page()
        try:
            ok = False
            for login_url in _LOGIN_URLS:
                try:
                    page.goto(login_url, wait_until="domcontentloaded", timeout=20000)
                    ok = _wait_for_form(page, timeout_ms=15000)
                    if ok:
                        break
                except Exception:
                    continue
            if not ok:
                print(f"[login] login form never appeared at any URL")
                print(f"[login] final url: {page.url}")
                return False
            page.wait_for_timeout(1000)
            # Fill credentials. Modern SPA: use visible type=email/password.
            email = page.locator('input[type="email"]:visible').first
            pwd = page.locator('input[type="password"]:visible').first
            email.fill(os.environ.get('LINKEDIN_EMAIL', ''))
            pwd.fill(os.environ.get('LINKEDIN_PASSWORD', ''))
            page.wait_for_timeout(500)
            # Click the form's "Sign in" button (nth(2) of all visible
            # buttons: 0=Apple, 1=Google, 2=email-signin)
            btn = page.locator('button:visible').nth(2)
            btn.wait_for(state="visible", timeout=5000)
            btn.click()
            print(f"[login] clicked Sign-in, url={page.url}")
            # Wait for the URL to change. LinkedIn's auth check takes
            # 5-10s. A single long wait works; polling causes the
            # browser event loop to overload.
            page.wait_for_timeout(20000)
            url = page.url
            print(f"[login] after 20s, url={url}")
            handled_2fa = False
            if "checkpoint" in url and "challenge" in url:
                handled_2fa = _handle_2fa(page, totp_secret)
            elif any(p in url for p in _LOGGED_IN_PATTERNS):
                handled_2fa = True
            elif "authwall" in url or "/signup" in url:
                handled_2fa = False
            print(f"[login] final: url={url}, handled={handled_2fa}")
            if not handled_2fa:
                print(f"[login] login did not complete: url={page.url}")
                return False
            try:
                # Wait for the post-login landing page to fully load
                page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass
            page.wait_for_timeout(2000)
            context.storage_state(path=storage_state_path)
            return True
        finally:
            context.close()
            browser.close()
