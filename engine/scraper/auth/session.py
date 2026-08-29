import json
import time
from pathlib import Path
from typing import Optional

from playwright.sync_api import Browser, BrowserContext

from scraper.logging_config import get_logger
from scraper.auth.credentials import Credentials, AuthenticationError
from scraper.auth.login_flow import LinkedInLogin

logger = get_logger("auth.session")


class SessionManager:
    def __init__(
        self,
        credentials: Credentials,
        storage_state_path: str = "storage_state.json",
        cookie_file: str = "cookies.json",
        email_selector: Optional[str] = None,
        password_selector: Optional[str] = None,
        submit_selector: Optional[str] = None,
        remember_selector: Optional[str] = None,
        login_timeout: int = 60000,
    ):
        self.credentials = credentials
        self.storage_state_path = Path(storage_state_path)
        self.cookie_file = Path(cookie_file)
        self.login_flow = LinkedInLogin(
            credentials=credentials,
            email_selector=email_selector,
            password_selector=password_selector,
            submit_selector=submit_selector,
            remember_selector=remember_selector,
            login_timeout=login_timeout,
        )

    def get_context(
        self,
        browser: Browser,
        user_agent: Optional[str] = None,
        viewport: Optional[dict] = None,
        locale: Optional[str] = None,
        timezone_id: Optional[str] = None,
    ) -> BrowserContext:
        # Priority 1: storage_state.json (cookies + localStorage + sessionStorage)
        if self.storage_state_path.exists():
            logger.info("storage_state_load_attempt", path=str(self.storage_state_path))
            try:
                context = browser.new_context(
                    storage_state=str(self.storage_state_path),
                    user_agent=user_agent,
                    viewport=viewport,
                    locale=locale,
                    timezone_id=timezone_id,
                )
                from scraper.browser import STEALTH_JS
                context.add_init_script(STEALTH_JS)

                if self._validate_context(context):
                    logger.info("storage_state_validated")
                    return context
                logger.warning("storage_state_invalid", path=str(self.storage_state_path))
                context.close()
            except Exception as e:
                logger.warning("storage_state_load_failed", error=str(e))

        # Priority 2: storage_state.json from login session
        login_state = Path("data/login_session.json")
        if login_state.exists():
            logger.info("login_session_load_attempt", path=str(login_state))
            try:
                context = browser.new_context(
                    storage_state=str(login_state),
                    user_agent=user_agent,
                    viewport=viewport,
                    locale=locale,
                    timezone_id=timezone_id,
                )
                from scraper.browser import STEALTH_JS
                context.add_init_script(STEALTH_JS)

                if self._validate_context(context):
                    logger.info("login_session_validated")
                    self._save_session(context)
                    return context
                logger.warning("login_session_invalid")
                context.close()
            except Exception as e:
                logger.warning("login_session_load_failed", error=str(e))

        # Priority 3: raw cookies (fallback, less reliable)
        if self.cookie_file.exists():
            logger.info("cookie_file_attempt", path=str(self.cookie_file))
            try:
                from scraper.auth import load_cookies, add_cookies_to_context
                context = self._create_context(browser, user_agent, viewport, locale, timezone_id)
                cookies = load_cookies(str(self.cookie_file))
                add_cookies_to_context(context, cookies)
                if self._validate_context(context):
                    logger.info("cookie_session_validated")
                    self._save_session(context)
                    return context
                logger.warning("cookie_session_invalid")
                context.close()
            except Exception as e:
                logger.warning("cookie_session_failed", error=str(e))

        # Priority 4: fresh login
        logger.info("session_creating_new_via_login")
        context = self._create_context(browser, user_agent, viewport, locale, timezone_id)
        page = context.new_page()

        if self.login_flow.login(page):
            self._save_session(context)
            page.close()
            return context

        page.close()
        context.close()
        raise AuthenticationError("Login failed - check credentials and try again")

    def _create_context(
        self,
        browser: Browser,
        user_agent: Optional[str] = None,
        viewport: Optional[dict] = None,
        locale: Optional[str] = None,
        timezone_id: Optional[str] = None,
    ) -> BrowserContext:
        kwargs = {}
        if user_agent:
            kwargs["user_agent"] = user_agent
        if viewport:
            kwargs["viewport"] = viewport
        if locale:
            kwargs["locale"] = locale
        if timezone_id:
            kwargs["timezone_id"] = timezone_id
        context = browser.new_context(**kwargs)

        from scraper.browser import STEALTH_JS
        context.add_init_script(STEALTH_JS)

        return context

    def _validate_context(self, context: BrowserContext) -> bool:
        try:
            page = context.new_page()
            start = time.time()
            page.goto(
                "https://www.linkedin.com/feed/",
                wait_until="domcontentloaded",
                timeout=15000,
            )
            page.wait_for_timeout(3000)
            url = page.url
            title = page.title()
            elapsed_ms = int((time.time() - start) * 1000)
            page.close()

            valid = "feed" in url and "login" not in url and "authwall" not in url
            logger.info(
                "session_validation_result",
                valid=valid,
                url=url,
                title=title,
                response_time_ms=elapsed_ms,
            )
            return valid
        except Exception as e:
            logger.error("session_validation_error", error=str(e))
            return False

    def _save_session(self, context: BrowserContext) -> None:
        try:
            context.storage_state(path=str(self.storage_state_path))
            logger.info("session_saved", path=str(self.storage_state_path))
        except Exception as e:
            logger.error("session_save_failed", error=str(e))
