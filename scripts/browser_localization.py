"""End-to-end locale and viewport checks. Use only with a disposable, seeded local demo."""

import argparse
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

DEPARTMENTS = ("electronics", "fashion", "shoes", "vegetables", "fruits", "meat-poultry", "dairy", "grocery")
SIZES = {
    "compact-phone": (320, 720),
    "phone": (390, 844),
    "ipad": (820, 1180),
    "ipad-landscape": (1180, 820),
    "laptop": (1366, 768),
}
ARABIC = r"[\u0620-\u064a]"


def check(page, lang):
    expect(page.locator("html")).to_have_attribute("lang", lang)
    expect(page.locator("html")).to_have_attribute("dir", "rtl" if lang == "ar" else "ltr")
    expect(page.locator("main h1")).to_be_visible()
    page.wait_for_load_state("load", timeout=8000)
    page.wait_for_function(
        """() => document.fonts.status === 'loaded' &&
        document.documentElement.scrollWidth === document.documentElement.clientWidth""",
        polling=50,
        timeout=5000,
    )
    if lang == "en":
        # Customer-entered content is deliberately not translated. Test fixtures are English.
        # The switch label is Arabic by design and is outside main.
        assert not re.search(ARABIC, page.locator("main").inner_text()), page.url
    return page.locator("main h1").inner_text()


def switch(page, lang):
    label = "English" if lang == "en" else "العربية"
    control = page.get_by_role("button", name=label, exact=True)
    expect(control).to_be_visible()
    bounds = control.bounding_box()
    assert bounds and bounds["height"] >= 44 and bounds["x"] >= 0
    assert bounds["x"] + bounds["width"] <= page.viewport_size["width"] + 1
    control.click()
    return check(page, lang)


def snapshot(page, directory, name):
    if directory:
        page.evaluate("""async () => {
            await document.fonts.ready;
            await Promise.all([...document.querySelectorAll('.card-media img, .hero-art')].map(async (img) => {
                img.loading = 'eager';
                await img.decode();
            }));
        }""")
        page.screenshot(path=directory / f"{name}.png", full_page=name == "checkout-en-phone")


def walk(browser, args, device, width, height):
    origin = args.origin.rstrip("/")
    context = browser.new_context(
        viewport={"width": width, "height": height}, has_touch=device != "laptop", locale="ar-EG"
    )
    page = context.new_page()
    page.set_default_timeout(4000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        assert page.goto(origin).ok
        ar_home = check(page, "ar")
        if device == "phone":
            snapshot(page, args.screenshots, "home-ar-phone")
        en_home = switch(page, "en")
        assert ar_home != en_home
        assert page.goto(origin).ok
        assert check(page, "en") == en_home
        if device == "phone":
            snapshot(page, args.screenshots, "home-en-phone")

        assert page.locator(".tiles a").count() == len(DEPARTMENTS)
        for department in DEPARTMENTS:
            page.locator(f'.tiles a[href$="/department/{department}/"]').click()
            name = check(page, "en")
            assert page.locator(".product-card").count() >= 2
            if device == "ipad" and department == "electronics":
                snapshot(page, args.screenshots, "electronics-en-ipad")
            assert switch(page, "ar") != name
            assert page.url.endswith(f"/ar/department/{department}/")
            assert page.locator(".product-card").count() >= 2
            assert switch(page, "en") == name
            page.locator("header .wordmark").click()
            assert check(page, "en") == en_home

        if page.locator("#assistant").is_visible():
            page.locator("[data-assistant-close]").click()
        page.locator("#search-query").fill("wave")
        expect(page.locator("#search-suggestions option").first).to_have_attribute(
            "value", "Wave Wireless Headphones"
        )
        with page.expect_navigation(wait_until="domcontentloaded", timeout=8000):
            page.locator(".search-button").click()
        check(page, "en")
        assert parse_qs(urlsplit(page.url).query)["q"] == ["wave"]
        switch(page, "ar")
        assert parse_qs(urlsplit(page.url).query)["q"] == ["wave"]
        switch(page, "en")
        page.locator(".product-card h3 a").click()
        assert "Wave" in check(page, "en")
        switch(page, "ar")
        switch(page, "en")
        page.locator("[data-assistant-toggle]").click()
        page.locator("#assistant-input").fill("عايز سماعات")
        page.locator(".assistant-form button").click()
        expect(page.locator("#assistant-feed p[lang=en]")).to_contain_text("in-stock")
        expect(page.locator("#assistant-feed nav a").first).to_have_attribute("href", "/en/products/wave/")
        page.locator("[data-assistant-close]").click()
        page.locator(".order-form button.primary").first.click()
        assert check(page, "en") == "Shopping cart"
        switch(page, "ar")
        assert page.locator(".cart-line").count() == 1
        switch(page, "en")
        page.get_by_role("link", name="Go to checkout").click()
        assert check(page, "en") == "Checkout"
        values = {
            "customer_name": "Demo Customer",
            "email": "screen-order@example.test",
            "phone": "01000000000",
            "address": "12 Example Road",
            "city": "Cairo",
            "region": "Cairo",
        }
        for key, value in values.items():
            page.locator(f'input[name="{key}"]').fill(value)
        switch(page, "ar")
        for key, value in values.items():
            expect(page.locator(f'input[name="{key}"]')).to_have_value(value)
        assert "ج.م." in page.locator("#id_delivery option:checked").inner_text()
        page.locator('button[value="review"]').click()
        expect(page.locator(".summary .total")).to_contain_text("١٬٥٢٩")
        switch(page, "en")
        expect(page.locator(".details-list")).to_contain_text(values["address"])
        expect(page.locator(".summary .total")).to_contain_text("1,529 EGP")
        expect(page.get_by_role("button", name="Place order")).to_be_visible()
        if device == "laptop":
            snapshot(page, args.screenshots, "checkout-en-laptop")
        elif device == "phone":
            snapshot(page, args.screenshots, "checkout-en-phone")
        page.get_by_role("button", name="Place order").click()
        assert check(page, "en") == "Order details"
        expect(page.locator(".order-id")).to_be_visible()
        switch(page, "ar")
        switch(page, "en")

        # Follow real storefront links for help, policies, authentication and protected account pages.
        page.locator(".nav-help").click()
        assert check(page, "en") == "Help center"
        switch(page, "ar")
        switch(page, "en")
        for name in ("shipping", "returns", "privacy", "terms"):
            policy = page.locator(f'footer a[href$="/info/{name}/"]')
            if policy.count():
                policy.click()
                original = check(page, "en")
                assert switch(page, "ar") != original
                assert switch(page, "en") == original
        page.get_by_role("link", name="Wishlist", exact=True).first.click()
        assert check(page, "en") == "Sign in"
        switch(page, "ar")
        assert parse_qs(urlsplit(page.url).query)["next"] == ["/ar/account/wishlist/"]
        switch(page, "en")
        assert parse_qs(urlsplit(page.url).query)["next"] == ["/en/account/wishlist/"]
        for label, ending in (
            ("Create account", "signup"),
            ("Reset password", "reset"),
            ("Verify your email", "verify/request"),
        ):
            page.get_by_role("link", name=label, exact=True).click()
            assert page.url.endswith(f"/en/account/{ending}/")
            switch(page, "ar")
            switch(page, "en")
            page.get_by_role("link", name="Wishlist", exact=True).first.click()
        page.locator('[name="username"]').fill(args.email)
        page.locator('[name="password"]').fill(args.password)
        page.get_by_role("button", name="Sign in").click()
        assert page.url.endswith("/en/account/wishlist/")
        check(page, "en")
        switch(page, "ar")
        switch(page, "en")
        page.get_by_role("link", name="Account", exact=True).click()
        assert check(page, "en") == "Your account"
        switch(page, "ar")
        switch(page, "en")
        for name in ("Your orders", "Support tickets", "Add address"):
            page.get_by_role("link", name=name, exact=True).click()
            check(page, "en")
            switch(page, "ar")
            switch(page, "en")
            page.get_by_role("link", name="Account", exact=True).click()
        page.get_by_role("link", name="Support tickets", exact=True).click()
        page.locator('[name="subject"]').fill("Example support request")
        page.locator('[name="body"]').fill("A disposable browser fixture with no customer information.")
        page.get_by_role("button", name="Submit request").click()
        assert check(page, "en") == "Example support request"
        switch(page, "ar")
        switch(page, "en")
        assert page.goto(f"{origin}/en/account/verify/").ok
        assert check(page, "en") == "Verify your email"
        switch(page, "ar")
        switch(page, "en")
        assert not errors, errors
        print(
            f"PASS {browser.browser_type.name} {browser.version} {device} {width}x{height} AR + EN", flush=True
        )
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    parser.add_argument("--browser", default="chromium", choices=["chromium", "firefox", "webkit"])
    parser.add_argument("--executable")
    parser.add_argument("--size", action="append", choices=tuple(SIZES))
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--email", required=True, help="Verified disposable seeded customer")
    parser.add_argument("--password", required=True, help="Disposable browser-test password")
    args = parser.parse_args()
    if urlsplit(args.origin).hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("Local demo only. Tests create cash-on-delivery orders.")
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        with getattr(playwright, args.browser).launch(executable_path=args.executable) as browser:
            for device in args.size or SIZES:
                walk(browser, args, device, *SIZES[device])
            no_script = browser.new_context(java_script_enabled=False, viewport={"width": 390, "height": 844})
            page = no_script.new_page()
            assert page.goto(f"{args.origin.rstrip('/')}/ar/").ok
            switch(page, "en")
            assert page.goto(args.origin).ok
            assert page.url.endswith("/en/")
            print(f"PASS {args.browser} native switch with JavaScript disabled", flush=True)
            no_script.close()


if __name__ == "__main__":
    main()
