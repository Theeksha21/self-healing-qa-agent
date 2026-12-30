import os

from playwright.sync_api import expect, sync_playwright

from core.runner import open_checkout


def test_checkout():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            open_checkout(page, os.getenv("QA_APP_VERSION", "v1"))
            page.fill("#customer-email", "shopper@example.com")
            page.click("#submit-order-btn")
            expect(page.get_by_text("Order Confirmed!", exact=True)).to_be_visible()
        finally:
            browser.close()
