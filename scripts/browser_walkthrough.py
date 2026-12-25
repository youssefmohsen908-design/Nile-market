"""Verify the English desktop walkthrough against the local disposable runtime."""

import argparse
import os
import re
import secrets
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = "http://127.0.0.1:8876"
ROOT = Path(__file__).resolve().parents[1]
MAIL = ROOT / ".walkthrough" / "mail"


def code_for(email, subject, existing=None):
    paths = set(MAIL.glob("*")) - (existing or set())
    for path in sorted(paths, key=lambda entry: entry.stat().st_mtime_ns, reverse=True):
        message = path.read_text(encoding="utf-8")
        if f"To: {email}" in message and f"Subject: {subject}" in message:
            if match := re.search(r"Your verification code: ([0-9]{6})", message):
                return match[1]
    raise AssertionError(f"No matching local verification email for {subject}")


def capture(page, folder, name):
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
        page.evaluate("""async () => {
            await document.fonts.ready;
            await Promise.all([...document.images].filter(img => img.complete && img.naturalWidth)
                .map(img => img.decode().catch(() => null)));
        }""")
        page.screenshot(path=folder / f"{name}.png", animations="disabled")


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth === document.documentElement.clientWidth")


def start_staff(page, email, password):
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Continue", exact=True).click()
    expect(page.get_by_role("heading", name="Verify admin sign in")).to_be_visible()


def run(args, customer_password):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US", color_scheme="light")
        page = ctx.new_page()
        failures = []
        requests = []
        page.on("pageerror", lambda err: failures.append(str(err)))
        ctx.on("request", lambda req: requests.append(req.url))
        assert page.goto(f"{ORIGIN}/").ok
        assert page.url.endswith("/en/")
        page.get_by_role("button", name="العربية", exact=True).click()
        expect(page.locator("html")).to_have_attribute("lang", "ar")
        page.get_by_role("button", name="English", exact=True).click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
        assert page.url.endswith("/en/")
        if page.locator("#assistant").is_visible():
            page.get_by_role("button", name="Close assistant").click()
        page.get_by_role("button", name="Open assistant").click()
        for question, reply in (
            ("Hello", "Welcome to Nile Market!"),
            ("Who are you, and who created you?", "Eng. Yousef Mohsen"),
            ("What are your services?", "electronics, clothing, shoes, accessories, and food"),
            ("I want an iPhone 18 Pro Max.", "its three color options"),
        ):
            page.locator("#assistant-input").fill(question)
            page.get_by_role("button", name="Send").click()
            expect(page.locator("#assistant-feed .bubble:not(.bubble-out)").last).to_contain_text(reply)
        page.get_by_role("link", name="Open Electronics", exact=True).scroll_into_view_if_needed()
        capture(page, args.screenshots, "walkthrough-01-assistant")
        page.get_by_role("link", name="Open Electronics", exact=True).click()
        assert page.url.endswith("/en/department/electronics/")
        page.locator(".product-card h3").get_by_role("link", name="iPhone 18 Pro Max", exact=True).click()
        for color in ("Silver", "Midnight", "Burgundy"):
            expect(page.get_by_role("button", name=color, exact=True)).to_be_visible()
        burgundy = page.get_by_role("button", name="Burgundy", exact=True)
        burgundy.click()
        expect(burgundy).to_have_attribute("aria-pressed", "true")
        expect(page.locator("[data-gallery-main]")).to_have_attribute(
            "src", re.compile(r"phone-burgundy\.svg$")
        )
        expect(page.locator(".detail-price b")).to_have_text("$1,299.00 USD")
        page.locator("[data-gallery-main]").evaluate("img => img.decode()")
        check_width(page)
        capture(page, args.screenshots, "walkthrough-02-burgundy")
        page.get_by_role("button", name="Buy now").click()
        expect(page.get_by_role("heading", name="Shopping cart")).to_be_visible()
        expect(page.locator(".cart-line")).to_contain_text("Burgundy")
        expect(page.locator(".summary")).to_contain_text("$1,299.00 USD")
        page.get_by_role("link", name="Go to checkout").click()
        customer = f"walkthrough-{secrets.token_hex(4)}@example.test"
        page.get_by_label("First name").fill("Demo")
        page.get_by_label("Last name").fill("Customer")
        page.get_by_label("Phone number").fill("01000000000")
        page.get_by_label("Email address").fill(customer)
        page.get_by_role("button", name="Continue", exact=True).click()
        expect(page.get_by_role("heading", name="Verify your email")).to_be_visible()
        page.get_by_label("Verification code").fill(code_for(customer, "Verify your Nile Market email"))
        page.get_by_role("button", name="Verify code", exact=True).click()
        expect(page.get_by_role("heading", name="Set your password")).to_be_visible()
        page.locator("#id_new_password1").fill(customer_password)
        page.locator("#id_new_password2").fill(customer_password)
        page.get_by_role("button", name="Activate account").click()
        expect(page.get_by_role("heading", name="Payment", exact=True)).to_be_visible()
        expect(page.locator(".video-summary")).to_contain_text("$1,299.00 USD")
        expect(page.locator(".video-summary")).to_contain_text("Burgundy")
        assert page.locator(".video-payment form").count() == 0
        fields = page.locator(".video-payment input")
        assert fields.count() == 4
        for field in fields.all():
            expect(field).to_be_disabled()
            expect(field).to_have_value("")
        expect(page.get_by_role("button", name="Pay now", exact=False)).to_be_disabled()
        expect(page.get_by_text("not payment methods")).to_be_visible()
        check_width(page)
        capture(page, args.screenshots, "walkthrough-03-empty-payment")
        csrf = ctx.cookies()
        csrf = next(cookie["value"] for cookie in csrf if cookie["name"] == "nile_walkthrough_csrf")
        assert ctx.request.post(f"{ORIGIN}/en/checkout/", headers={"X-CSRFToken": csrf}).status == 405
        page.get_by_role("link", name="Account", exact=True).click()
        page.get_by_role("link", name="Your orders", exact=True).click()
        expect(page.get_by_text("No orders yet.")).to_be_visible()

        # A staff password used at the customer sign-in does not unlock Operations.
        admin = browser.new_context(
            viewport={"width": 1440, "height": 900}, locale="en-US", color_scheme="light"
        )
        admin_page = admin.new_page()
        admin_page.on("pageerror", lambda err: failures.append(str(err)))
        admin.on("request", lambda req: requests.append(req.url))
        admin_page.goto(f"{ORIGIN}/")
        admin_page.goto(f"{ORIGIN}/en/account/login/")
        admin_page.locator("#id_username").fill(args.staff_email)
        admin_page.locator("#id_password").fill(args.staff_password)
        admin_page.get_by_role("button", name="Sign in").click()
        admin_page.goto(f"{ORIGIN}/admin/")
        expect(admin_page.get_by_role("heading", name="Admin sign in", exact=True)).to_be_visible()
        before = set(MAIL.glob("*"))
        start_staff(admin_page, args.staff_email, args.staff_password)
        otp = code_for(args.staff_email, "Nile Market demo staff code", before)
        admin_page.goto(f"{ORIGIN}/admin/")
        expect(admin_page.get_by_role("heading", name="Admin sign in", exact=True)).to_be_visible()
        admin_page.goto(f"{ORIGIN}/admin/demo-verify/")
        capture(admin_page, args.screenshots, "walkthrough-04-admin-code")
        wrong = "000000" if otp != "000000" else "111111"
        admin_page.get_by_label("Verification code").fill(wrong)
        admin_page.get_by_role("button", name="Verify and sign in").click()
        expect(admin_page.get_by_text("Invalid code. Try again.")).to_be_visible()
        admin_page.get_by_label("Verification code").fill(otp)
        admin_page.get_by_role("button", name="Verify and sign in").click()
        assert admin_page.url.endswith("/admin/")
        expect(admin_page.get_by_text("Store management", exact=True).last).to_be_visible()
        capture(admin_page, args.screenshots, "walkthrough-05-operations")
        admin_page.goto(f"{ORIGIN}/admin/demo-verify/")
        assert not admin_page.url.endswith("/demo-verify/")
        assert not failures, failures
        assert all(url.startswith(f"{ORIGIN}/") for url in requests), requests
        print(
            "PASS desktop walkthrough: signup + cart retained, disabled empty payment, blocked staff access before genuine OTP, correct OTP opens Operations; no external browser requests"
        )
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staff-email", default="staff@example.test")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    args.staff_password = os.environ["NILE_WALKTHROUGH_STAFF_PASSWORD"]
    run(args, secrets.token_urlsafe(18))


if __name__ == "__main__":
    main()
