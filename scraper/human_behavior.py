import random
import time
from typing import Optional

from playwright.sync_api import Page

from scraper.logging_config import get_logger

logger = get_logger("human_behavior")


def human_type(page: Page, selector: str, text: str, min_delay: int = 50, max_delay: int = 200) -> None:
    page.fill(selector, "")
    for i, char in enumerate(text):
        page.type(selector, char, delay=random.randint(min_delay, max_delay))
        if random.random() < 0.05:
            time.sleep(random.uniform(0.1, 0.5))
        if random.random() < 0.02 and i > 0:
            page.press(selector, "Backspace")
            time.sleep(random.uniform(0.05, 0.15))
            page.type(selector, char, delay=random.randint(min_delay, max_delay))


def human_click(page: Page, selector: str) -> None:
    try:
        element = page.locator(selector).first
        box = element.bounding_box()
        if box:
            x = box["x"] + random.uniform(0.2, 0.8) * box["width"]
            y = box["y"] + random.uniform(0.2, 0.8) * box["height"]
            page.mouse.move(x, y, steps=random.randint(5, 15))
            time.sleep(random.uniform(0.05, 0.15))
    except Exception:
        pass
    page.click(selector)


def human_scroll(page: Page, max_scrolls: int = 5) -> None:
    try:
        total = page.evaluate("document.body.scrollHeight")
    except Exception:
        return

    position = 0
    scrolls = 0
    while position < total and scrolls < max_scrolls:
        step = random.randint(300, 800)
        position += step
        page.evaluate(f"window.scrollTo(0, {min(position, total)})")
        time.sleep(random.uniform(0.3, 0.8))
        scrolls += 1
        if random.random() < 0.1:
            page.evaluate(f"window.scrollTo(0, {max(0, position - random.randint(50, 200))})")
            time.sleep(random.uniform(0.1, 0.3))


def random_mouse_movement(page: Page) -> None:
    try:
        x = random.randint(100, 1800)
        y = random.randint(100, 900)
        page.mouse.move(x, y, steps=random.randint(5, 15))
        time.sleep(random.uniform(0.3, 0.8))
    except Exception:
        pass


def random_page_interaction(page: Page) -> None:
    actions = [
        lambda: random_mouse_movement(page),
        lambda: page.mouse.wheel(0, random.randint(-100, 100)),
    ]
    random.choice(actions)()
    time.sleep(random.uniform(0.5, 1.5))


def pre_scrape_behavior(page: Page) -> None:
    logger.debug("pre_scrape_behavior_started")
    random_mouse_movement(page)
    time.sleep(random.uniform(0.5, 1.0))
    human_scroll(page, max_scrolls=3)
    logger.debug("pre_scrape_behavior_completed")
