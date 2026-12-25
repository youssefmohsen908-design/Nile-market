"""Run against a dedicated demo database. This script places test COD orders."""

import argparse
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

SIZES = {"desktop": (1440, 900), "tablet": (820, 1180), "mobile": (390, 844)}
DEPARTMENTS = ["electronics", "fashion", "shoes", "vegetables", "fruits", "meat-poultry", "dairy", "grocery"]


def run(browser, origin, shots, full):
    for language in ("en", "ar"):
        for device, (width, height) in SIZES.items():
            page = browser.new_page(viewport={"width": width, "height": height}, has_touch=device != "desktop")
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            prefixes = f"{origin}/{language}"
            response = page.goto(f"{prefixes}/", wait_until="networkidle")
            assert response.ok
            expect(page.locator("html")).to_have_attribute("dir", "rtl" if language == "ar" else "ltr")
            assert page.evaluate("document.documentElement.scrollWidth") == width
            if shots and device == "desktop" and language == "en":
                page.screenshot(path=shots / "home-en.png")
            if page.locator("#assistant").is_visible():
                page.locator("[data-assistant-close]").click()
            if full:
                for department in DEPARTMENTS:
                    assert page.goto(f"{prefixes}/department/{department}/").ok
                    assert page.locator(".product-card").count() >= 2
                    assert page.evaluate("document.documentElement.scrollWidth") == width
            page.goto(f"{prefixes}/department/electronics/", wait_until="networkidle")
            if shots:
                if device in {"desktop", "mobile"}:
                    page.screenshot(path=shots / f"electronics-{language}-{device}.png")
            page.locator("#search-query").fill("wave")
            page.locator(".search-button").click()
            expect(page.locator(".product-card")).to_have_count(1)
            page.locator(".product-card h3 a").click()
            expect(page.locator("h1")).to_contain_text("ويف" if language == "ar" else "Wave")
            page.locator(".order-form button[type=submit], .order-form button.primary").first.click()
            expect(page).to_have_url(f"{prefixes}/cart/")
            expect(page.locator(".cart-line")).to_have_count(1)
            page.locator('a[href$="/checkout/"]').last.click()
            values = {
                "customer_name": "Demo Customer",
                "email": f"{language}-{device}@example.test",
                "phone": "01000000000",
                "address": "12 Example Road",
                "city": "Cairo",
                "region": "Cairo",
            }
            for field, value in values.items():
                page.locator(f'input[name="{field}"]').fill(value)
            page.locator('button[value="review"]').click()
            expect(page.locator('button[value="confirm"]')).to_be_visible()
            expect(page.locator(".summary .total")).to_contain_text("١٬٥٢٩" if language == "ar" else "1,529")
            if shots and language == "ar" and device == "mobile":
                page.screenshot(path=shots / "checkout-ar-mobile.png", full_page=True)
            page.locator('button[value="confirm"]').click()
            expect(page.locator(".order-id")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth") == width
            page.goto(f"{prefixes}/account/verify/", wait_until="networkidle")
            expect(page.locator(".otp-slots span").first).to_be_visible()
            page.locator('input[name="code"]').fill("١٢٣٤٥٦" if language == "ar" else "123456")
            expect(page.locator(".otp-slots")).to_contain_text("123456")
            page.locator('input[name="code"]').fill("")
            if shots and language == "ar" and device == "desktop":
                page.screenshot(path=shots / "verification-ar.png")
            page.goto(f"{prefixes}/", wait_until="networkidle")
            if not page.locator("#assistant").is_visible():
                page.locator("[data-assistant-toggle]").click()
            page.locator("#assistant-input").fill("عايز سماعات" if language == "ar" else "Show me headphones")
            page.locator(".assistant-form button").click()
            expect(page.locator("#assistant-feed nav a").first).to_contain_text(
                "ويف" if language == "ar" else "Wave", timeout=10000
            )
            if errors:
                raise AssertionError(errors)
            print(f"PASS {browser.browser_type.name} {browser.version}: {language} {device} {width}x{height}")
            page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    parser.add_argument("--browser", default="chromium", choices=["chromium", "firefox", "webkit"])
    parser.add_argument("--executable")
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--all-departments", action="store_true")
    args = parser.parse_args()
    if urlsplit(args.origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("Run against local demo only. This script creates test orders.")
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        engine = getattr(playwright, args.browser)
        with engine.launch(executable_path=args.executable) as browser:
            run(browser, args.origin.rstrip("/"), args.screenshots, args.all_departments)


if __name__ == "__main__":
    main()
