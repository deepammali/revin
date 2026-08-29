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

    DEFAULT_EMAIL_SELECTOR = "#username"
    DEFAULT_PASSWORD_SELECTOR = "#password"
    DEFAULT_SUBMIT_SELECTOR = 'button[type="submit"]'
    DEFAULT_REMEMBER_SELECTOR = 'input[name="rememberMeOptIn"]'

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
        self.email_selector = email_selector or self.DEFAULT_EMAIL_SELECTOR
        self.password_selector = password_selector or self.DEFAULT_PASSWORD_SELECTOR
        self.submit_selector = submit_selector or self.DEFAULT_SUBMIT_SELECTOR
        self.remember_selector = remember_selector or self.DEFAULT_REMEMBER_SELECTOR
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

    def _fill_credentials(self, page: Page) -> bool:
        try:
            page.wait_for_selector(self.email_selector, timeout=10000)

            page.fill(self.email_selector, "")
            for char in self.credentials.email:
                page.type(self.email_selector, char, delay=random.randint(50, 150))
            logger.info(
                "email_filled",
                selector=self.email_selector,
                email_masked=self.credentials.mask_email(),
            )

            page.fill(self.password_selector, "")
            for char in self.credentials.password:
                page.type(self.password_selector, char, delay=random.randint(50, 150))
            logger.info("password_filled", selector=self.password_selector)

            try:
                page.check(self.remember_selector)
                logger.debug("remember_me_checked", selector=self.remember_selector)
            except Exception:
                logger.debug("remember_me_not_found", selector=self.remember_selector)

            return True
        except Exception as e:
            logger.error("credentials_fill_failed", error=str(e))
            return False

    def _submit_login(self, page: Page) -> bool:
        try:
            start = time.time()
            page.click(self.submit_selector)
            elapsed_ms = int((time.time() - start) * 1000)
            logger.info(
                "login_submitted",
                selector=self.submit_selector,
                wait_time_ms=elapsed_ms,
            )
            return True
        except Exception as e:
            logger.error("login_submit_failed", error=str(e))
            return False

    def _wait_for_login_success(self, page: Page) -> bool:
        try:
            page.wait_for_load_state("networkidle", timeout=self.login_timeout)
            page.wait_for_timeout(3000)

            challenge = detect_challenge(page)
            if challenge:
                logger.warning(
                    "challenge_detected",
                    type=challenge.type,
                    url=page.url,
                    title=page.title(),
                    details=challenge.details,
                )
                if challenge.type == "captcha":
                    logger.error("captcha_headless_cannot_solve", url=page.url)
                    return False
                return False

            url = page.url
            title = page.title()
            logger.info("login_page_settled", url=url, title=title)

            if self._is_login_page(url, title):
                logger.error("still_on_login_page", url=url, title=title)
                return False

            if "feed" in url or "in/" in url:
                logger.info("login_success", final_url=url, title=title)
                return True

            logger.warning("login_uncertain", url=url, title=title)
            return True

        except Exception as e:
            logger.error("login_wait_failed", error=str(e), url=page.url, title=page.title())
            return False

    def _is_login_page(self, url: str, title: str) -> bool:
        return "login" in url or "authwall" in url or title == "Sign In | LinkedIn"
