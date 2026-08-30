import logging
from contextlib import contextmanager
from typing import Dict, Generator, List, Literal, Optional, TypedDict

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, sync_playwright

from .config import BrowserConfig, DEFAULT_CONFIG

logger = logging.getLogger(__name__)

STEALTH_JS = """
// Override navigator.webdriver
Object.defineProperty(navigator, 'webdriver', {
    get: () => undefined
});

// Override navigator.plugins
Object.defineProperty(navigator, 'plugins', {
    get: () => [1, 2, 3, 4, 5]
});

// Override navigator.languages
Object.defineProperty(navigator, 'languages', {
    get: () => ['en-US', 'en']
});

// Override chrome runtime
window.chrome = {
    runtime: {},
    loadTimes: function() {},
    csi: function() {},
    app: {}
};

// Override permissions
const originalQuery = window.navigator.permissions.query;
window.navigator.permissions.query = (parameters) => (
    parameters.name === 'notifications' ?
        Promise.resolve({ state: Notification.permission }) :
        originalQuery(parameters)
);

// WebGL vendor and renderer
const getParameter = WebGLRenderingContext.prototype.getParameter;
WebGLRenderingContext.prototype.getParameter = function(parameter) {
    if (parameter === 37445) {
        return 'Intel Inc.';
    }
    if (parameter === 37446) {
        return 'Intel Iris OpenGL Engine';
    }
    return getParameter.apply(this, arguments);
};
"""


class ViewportDict(TypedDict):
    width: int
    height: int


WaitUntil = Literal["commit", "domcontentloaded", "load", "networkidle"]


class BrowserManager:
    def __init__(self, config: Optional[BrowserConfig] = None):
        self.config = config or DEFAULT_CONFIG.browser
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None

    def __enter__(self) -> "BrowserManager":
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=self.config.headless, slow_mo=200)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    @contextmanager
    def new_context(self, **kwargs) -> Generator[BrowserContext, None, None]:
        assert self._browser is not None
        viewport = ViewportDict(width=self.config.viewport["width"], height=self.config.viewport["height"])
        context = self._browser.new_context(
            user_agent=self.config.user_agent,
            viewport=viewport,
            locale=self.config.locale,
            timezone_id=self.config.timezone_id,
            **kwargs,
        )
        context.add_init_script(STEALTH_JS)
        try:
            yield context
        finally:
            context.close()

    @contextmanager
    def new_page(self, context: Optional[BrowserContext] = None, **kwargs) -> Generator[Page, None, None]:
        if context is None:
            with self.new_context() as ctx:
                page = ctx.new_page(**kwargs)
                try:
                    yield page
                finally:
                    page.close()
        else:
            page = context.new_page(**kwargs)
            try:
                yield page
            finally:
                page.close()

    def create_context(self, **kwargs) -> BrowserContext:
        assert self._browser is not None
        viewport = ViewportDict(width=self.config.viewport["width"], height=self.config.viewport["height"])
        context = self._browser.new_context(
            user_agent=self.config.user_agent,
            viewport=viewport,
            locale=self.config.locale,
            timezone_id=self.config.timezone_id,
            **kwargs,
        )
        context.add_init_script(STEALTH_JS)
        return context


def navigate_and_wait(
    page: Page,
    url: str,
    wait_selector: Optional[str] = None,
    timeout: Optional[int] = None,
    wait_until: WaitUntil = "domcontentloaded",
) -> bool:
    timeout = timeout or DEFAULT_CONFIG.browser.timeout
    try:
        page.goto(url, wait_until=wait_until, timeout=timeout)
        if wait_selector:
            page.wait_for_selector(wait_selector, timeout=timeout)
        return True
    except Exception as e:
        logger.error(f"Navigation failed for {url}: {e}")
        return False


def scroll_to_bottom(page: Page, pause: Optional[int] = None) -> None:
    pause = pause or DEFAULT_CONFIG.browser.scroll_pause
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(pause)


def wait_for_any_selector(page: Page, selectors: List[str], timeout: Optional[int] = None) -> Optional[str]:
    timeout = timeout or DEFAULT_CONFIG.browser.wait_timeout
    for selector in selectors:
        try:
            page.wait_for_selector(selector, timeout=timeout)
            return selector
        except Exception:
            continue
    return None