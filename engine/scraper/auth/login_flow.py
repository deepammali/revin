import random
import time
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page

from scraper.logging_config import get_logger
from scraper.auth.credentials import Credentials, AuthenticationError
from scraper.auth.challenges import detect_challenge

logger = get_logger("auth.login")


class LinkedInLogin:
    LOGIN_URL = "https://www.linkedin.com/login"
    FEED_URL = "https://www.linkedin.com/feed/"

    EMAIL_SELECTORS = [
        "input[type='email']:visible",
        "input[type='email']",
        "#username",
        "input[name='session_key']",
    ]
    PASSWORD_SELECTORS = [
        "input[type='password']:visible",
        "input[type='password']",
        "#password",
        "input[name='session_password']",
    ]
    SUBMIT_SELECTORS = [
        "button[type='submit']:visible",
        'button[type="submit"]',
        "button[data-litms-control-urn='login-submit']",
        "button:has-text('Sign in'):visible",
        "button:has-text('Sign in')",
    ]

    def __init__(
        self,
        credentials: Credentials,
        email_selector: Optional[str] = None,
        password_selector: Optional[str] = None,
        submit_selector: Optional[str] = None,
        remember_selector: Optional[str] = None,
        login_timeout: int = 60000,
    ):
        self.credentials = credentials
        self.login_timeout = login_timeout

    def login(self, page: Page) -> bool:
        logger.info(
            "login_started",
            email_masked=self.credentials.mask_email(),
            url=self.LOGIN_URL,
        )

        if not self._navigate_to_login(page):
            return False

        if not self._fill_credentials(page):
            return False

        if not self._submit_login(page):
            return False

        return self._wait_for_login_success(page)

    def _navigate_to_login(self, page: Page) -> bool:
        try:
            start = time.time()
            page.goto(self.LOGIN_URL, wait_until="domcontentloaded", timeout=self.login_timeout)
            elapsed_ms = int((time.time() - start) * 1000)
            logger.info(
                "login_page_loaded",
                url=page.url,
                title=page.title(),
                load_time_ms=elapsed_ms,
            )
            return True
        except Exception as e:
            logger.error("login_page_load_failed", error=str(e), url=self.LOGIN_URL)
            return False

    def _find_element(self, page: Page, selectors: list, timeout: int = 5000) -> Optional[str]:
        for sel in selectors:
            try:
                loc = page.locator(sel)
                count = loc.count()
                if count == 0:
                    continue
                if count == 1:
                    if loc.first.is_visible():
                        return sel
                else:
                    for i in range(count):
                        if loc.nth(i).is_visible():
                            return sel
            except Exception:
                continue
        return None

    def _fill_credentials(self, page: Page) -> bool:
        try:
            page.wait_for_load_state("domcontentloaded")
            page.wait_for_timeout(2000)

            email_sel = self._find_element(page, self.EMAIL_SELECTORS, timeout=10000)
            if not email_sel:
                logger.error("email_field_not_found", selectors=self.EMAIL_SELECTORS, url=page.url)
                return False

            page.fill(email_sel, "")
            for char in self.credentials.email:
                page.type(email_sel, char, delay=random.randint(50, 150))
            logger.info("email_filled", selector=email_sel, email_masked=self.credentials.mask_email())

            password_sel = self._find_element(page, self.PASSWORD_SELECTORS, timeout=5000)
            if not password_sel:
                logger.error("password_field_not_found", selectors=self.PASSWORD_SELECTORS)
                return False

            page.fill(password_sel, "")
            for char in self.credentials.password:
                page.type(password_sel, char, delay=random.randint(50, 150))
            logger.info("password_filled", selector=password_sel)

            return True
        except Exception as e:
            logger.error("credentials_fill_failed", error=str(e))
            return False

    def _submit_login(self, page: Page) -> bool:
        try:
            submit_sel = self._find_element(page, self.SUBMIT_SELECTORS, timeout=5000)
            if submit_sel:
                # Button is type="button" — use Enter key on password field instead
                pass_sel = self._find_element(page, self.PASSWORD_SELECTORS, timeout=3000)
                if pass_sel:
                    page.locator(pass_sel).first.focus()
                    page.keyboard.press("Enter")
                    logger.info("login_submitted_via_enter")
                    return True

            # Ultimate fallback: form.submit() if form exists
            try:
                page.locator("form").first.evaluate("el => el.submit()")
                logger.info("login_submitted_via_form")
                return True
            except Exception:
                logger.error("submit_all_methods_failed")
                return False
        except Exception as e:
            logger.error("login_submit_failed", error=str(e))
            return False

    def _wait_for_login_success(self, page: Page) -> bool:
        try:
            # Initial wait for redirect or challenge
            page.wait_for_timeout(15000)

            url = page.url
            title = page.title()
            logger.info("login_page_settled", url=url, title=title)

            if "feed" in url or "/in/" in url:
                logger.info("login_success", final_url=url, title=title)
                return True

            # Check for checkpoint/2FA challenge
            challenge = detect_challenge(page)
            if challenge and challenge.type in ("checkpoint", "suspicious_activity"):
                logger.warning("checkpoint_detected_waiting_for_approval", type=challenge.type, url=url)
                # Wait longer for mobile approval (up to 60s total)
                for _ in range(9):
                    page.wait_for_timeout(5000)
                    url = page.url
                    if "feed" in url or "/in/" in url:
                        logger.info("login_success_after_checkpoint", final_url=url)
                        return True
                    # Re-check challenge status
                    ch = detect_challenge(page)
                    if not ch or ch.type not in ("checkpoint", "suspicious_activity"):
                        break
                logger.error("checkpoint_timeout", url=page.url)
                return False

            if challenge:
                logger.warning("challenge_detected", type=challenge.type, url=url, title=title)
                return False

            error_text = self._get_login_error(page)
            if error_text:
                logger.error("login_error_from_linkedin", error=error_text)
                return False

            if self._is_login_page(url, title):
                logger.error("still_on_login_page", url=url)
                return False

            logger.warning("login_uncertain", url=url, title=title)
            return True

        except Exception as e:
            logger.error("login_wait_failed", error=str(e), url=page.url, title=page.title())
            return False

    def _get_login_error(self, page: Page) -> str:
        selectors = [
            ".form__error--static",
            "[role='alert']",
            ".alert-content",
            ".login-error",
            "p.body",
        ]
        for sel in selectors:
            try:
                loc = page.locator(sel)
                for i in range(loc.count()):
                    txt = loc.nth(i).inner_text().strip()
                    if txt and len(txt) > 3:
                        return txt
            except Exception:
                continue
        return ""

    def _is_login_page(self, url: str, title: str) -> bool:
        return "login" in url or "authwall" in url or title == "Sign In | LinkedIn"
