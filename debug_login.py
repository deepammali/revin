import time
from playwright.sync_api import sync_playwright
from scraper.browser import STEALTH_JS

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context()
    context.add_init_script(STEALTH_JS)
    page = context.new_page()

    page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3000)

    # Find visible email input
    email_inputs = page.locator("input[type='email']")
    for i in range(email_inputs.count()):
        if email_inputs.nth(i).is_visible():
            email_inputs.nth(i).fill("badcredentials@test.com")
            break

    page.wait_for_timeout(500)

    # Find visible password input
    pass_inputs = page.locator("input[type='password']")
    for i in range(pass_inputs.count()):
        if pass_inputs.nth(i).is_visible():
            pass_inputs.nth(i).fill("badpassword123")
            break

    page.wait_for_timeout(500)

    # Click sign in
    btns = page.locator("button:has-text('Sign in')")
    for i in range(btns.count()):
        if btns.nth(i).is_visible():
            btns.nth(i).click()
            break

    page.wait_for_timeout(5000)

    print(f"URL: {page.url}")
    print(f"Title: {page.title()}")

    # Get ALL text on page
    body_text = page.locator("body").inner_text()
    print(f"\n--- BODY TEXT ---\n{body_text[:3000]}")

    # Save HTML
    with open("debug_after_submit.html", "w") as f:
        f.write(page.content())
    print("\nHTML saved to debug_after_submit.html")

    context.close()
    browser.close()
