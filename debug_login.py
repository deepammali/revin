import time
from playwright.sync_api import sync_playwright
from scraper.browser import STEALTH_JS

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context()
    context.add_init_script(STEALTH_JS)
    page = context.new_page()

    page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(5000)

    html = page.content()
    with open("debug_login.html", "w") as f:
        f.write(html)

    print(f"URL: {page.url}")
    print(f"Title: {page.title()}")
    print(f"HTML length: {len(html)}")
    print()

    inputs = page.locator("input").all()
    print(f"Found {len(inputs)} input elements:")
    for inp in inputs:
        try:
            attrs = page.evaluate("""el => {
                return {
                    type: el.type, name: el.name, id: el.id,
                    placeholder: el.placeholder, ariaLabel: el.getAttribute('aria-label'),
                    className: el.className, visible: el.offsetParent !== null
                }
            }""", inp.element_handle())
            print(f"  {attrs}")
        except:
            pass

    print()
    buttons = page.locator("button").all()
    print(f"Found {len(buttons)} button elements:")
    for btn in buttons:
        try:
            text = btn.inner_text()
            print(f"  text='{text}'")
        except:
            pass

    context.close()
    browser.close()
