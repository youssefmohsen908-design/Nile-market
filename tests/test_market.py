import hashlib
import hmac
import json
import re
from decimal import Decimal
from io import BytesIO
from time import time
from unittest.mock import patch

from accounts.models import User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from market.models import (
    Audit,
    Brand,
    Category,
    Delivery,
    Department,
    Notification,
    Order,
    Payment,
    PaymentEvent,
    Product,
    ReturnRequest,
    Review,
    StoreSettings,
    Ticket,
    Variant,
)
from market.services import transition_order
from PIL import Image


class MarketTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.one = User.objects.create_user(
            "buyer@example.test", "Test only passphrase 85!", email_verified=True
        )
        cls.two = User.objects.create_user(
            "other@example.test", "Test only passphrase 72!", email_verified=True
        )
        cls.department = Department.objects.create(
            name_en="Electronics", name_ar="الإلكترونيات", slug="electronics"
        )
        cls.category = Category.objects.create(
            name_en="Headphones", name_ar="سماعات رأس", slug="headphones", department=cls.department
        )
        cls.brand = Brand.objects.create(name_en="Wave Audio", name_ar="ويف", slug="wave-audio")
        cls.product = Product.objects.create(
            name_en="Wave Wireless Headphones",
            name_ar="سماعات ويف اللاسلكية",
            slug="wave",
            category=cls.category,
            brand=cls.brand,
            price="1499.00",
            featured=True,
        )
        cls.variant = Variant.objects.create(product=cls.product, sku="WAVE-PRO", stock=12)
        cls.delivery = Delivery.objects.create(
            name_en="Standard", name_ar="العادي", slug="standard", fee="30.00", enabled=True
        )
        StoreSettings.objects.create(cod_enabled=True, return_days=14)

    def setUp(self):
        cache.clear()

    def add(self, client=None, count=1):
        return (client or self.client).post(
            "/en/cart/change/", {"variant": self.variant.pk, "quantity": count, "mode": "add", "price": "0.01"}
        )

    def checkout_fields(self, client=None, method="cod"):
        client = client or self.client
        client.get("/en/checkout/")
        return {
            "key": client.session["checkout_keys"][-1],
            "customer_name": "Reference Customer",
            "email": "buyer@example.test",
            "phone": "01000000000",
            "address": "Example Road",
            "city": "Cairo",
            "region": "Cairo",
            "delivery": self.delivery.pk,
            "method": method,
        }

    def place(self, client=None, count=1, method="cod"):
        client = client or self.client
        self.assertEqual(self.add(client, count).status_code, 302)
        fields = self.checkout_fields(client, method)
        prepared = client.post("/en/checkout/", {**fields, "stage": "review"})
        self.assertContains(prepared, "Place order")
        amount = prepared.context["quote"]["total"]
        response = client.post("/en/checkout/", {**fields, "accepted_total": amount, "stage": "confirm"})
        self.assertEqual(response.status_code, 302, response.content[:600])
        return Order.objects.get(idempotency_key=fields["key"]), fields, response.url

    def test_seed_preserves_reference_prices_and_populates_all_departments(self):
        call_command("seed_reference")
        self.assertEqual(Department.objects.count(), 8)
        self.assertEqual(Product.objects.filter(reference=True).count(), 17)
        self.assertEqual(Product.objects.get(slug="pulse").price, Decimal("1299.00"))
        self.assertEqual(Product.objects.get(slug="pebble").price, Decimal("899.00"))
        self.assertEqual(Product.objects.get(slug="drift").price, Decimal("749.00"))
        self.assertEqual(Product.objects.get(slug="wave").price, Decimal("1499.00"))
        for department in Department.objects.all():
            for lang in ("ar", "en"):
                self.assertContains(
                    self.client.get(f"/{lang}/department/{department.slug}/"), 'class="product-card"'
                )

    def test_locale_default_and_public_links(self):
        self.assertRedirects(self.client.get("/"), "/ar/")
        self.assertContains(self.client.get("/ar/products/wave/"), '<html lang="ar" dir="rtl">')
        self.assertContains(self.client.get("/en/products/wave/"), '<html lang="en" dir="ltr">')
        self.assertContains(self.client.get("/ar/products/wave/"), "١٬٤٩٩")
        self.assertContains(self.client.get("/ar/products/wave/"), "/en/products/wave/")

    @override_settings(PRODUCTION=True, INDEXABLE=True, SITE_URL="https://testserver")
    def test_indexable_product_metadata_sitemap_and_no_private_discovery(self):
        page = self.client.get("/en/products/wave/")
        self.assertContains(page, "https://schema.org/Product")
        self.assertContains(page, 'itemprop="price" content="1499.00"')
        self.assertContains(page, 'hreflang="ar" href="https://testserver/ar/products/wave/"')
        self.assertContains(page, 'rel="canonical" href="https://testserver/en/products/wave/"')
        self.assertContains(self.client.get("/sitemap.xml"), "/ar/products/wave/")
        self.assertContains(self.client.get("/sitemap.xml"), "/en/department/electronics/")
        self.assertNotContains(self.client.get("/sitemap.xml"), "/admin/")
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /ar/account/")
        self.assertIn("noindex", self.client.get("/en/cart/").headers["X-Robots-Tag"])

    def test_staging_robots(self):
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /")
        self.assertEqual(self.client.get("/sitemap.xml").status_code, 404)

    def test_search_filters_slug_price_sku_and_malformed_numbers(self):
        for query in ["wave", "WAVE-PRO", "headphones", "ويف", "Wave Audio"]:
            self.assertEqual(self.client.get("/api/v1/products/", {"q": query}).json()["count"], 1)
        self.assertEqual(self.client.get("/api/v1/products/", {"max": "1000"}).json()["count"], 0)
        self.assertEqual(self.client.get("/api/v1/products/", {"min": "NaN"}).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/products/", {"sort": "popular"}).status_code, 200)

    def test_catalog_and_account_escape_stored_user_content(self):
        self.product.description_en = "<script>alert(11)</script>"
        self.product.save()
        self.assertNotContains(self.client.get("/en/products/wave/"), "<script>alert(11)</script>")
        self.assertContains(self.client.get("/en/products/wave/"), "&lt;script&gt;")
        self.assertIn("script-src 'self'", self.client.get("/en/").headers["Content-Security-Policy"])

    def test_cart_add_remove_reject_zero_price_and_excess_quantity(self):
        self.add(count=2)
        self.assertContains(self.client.get("/en/cart/"), "2,998 EGP")
        self.add(count=99)
        self.assertContains(self.client.get("/en/cart/"), "2,998 EGP")
        self.client.post("/en/cart/change/", {"variant": self.variant.pk, "quantity": 0})
        self.assertContains(self.client.get("/en/cart/"), "Your cart is empty.")

    def test_cart_merges_after_login_and_persists(self):
        self.add(count=3)
        self.client.post(
            "/en/account/login/", {"username": self.one.email, "password": "Test only passphrase 85!"}
        )
        self.assertContains(self.client.get("/en/cart/"), "4,497 EGP")
        client = Client()
        client.force_login(self.one)
        self.assertContains(client.get("/en/cart/"), "4,497 EGP")

    def test_checkout_amend_price_and_recheck_stock_before_confirmation(self):
        self.add(count=2)
        fields = self.checkout_fields()
        quoted = self.client.post("/en/checkout/", {**fields, "stage": "review"})
        amount = quoted.context["quote"]["total"]
        self.assertEqual(amount, Decimal("3028.00"))
        self.product.price = Decimal("1600.00")
        self.product.save()
        response = self.client.post("/en/checkout/", {**fields, "stage": "confirm", "accepted_total": amount})
        self.assertContains(response, "The total changed")
        self.variant.stock = 1
        self.variant.save()
        self.assertContains(
            self.client.post("/en/checkout/", {**fields, "stage": "confirm", "accepted_total": "3230.00"}),
            "Some items are no longer available",
        )
        self.assertFalse(Order.objects.exists())

    def test_guest_cod_checkout_is_idempotent_and_link_is_private(self):
        order, fields, url = self.place(count=2)
        self.variant.refresh_from_db()
        self.assertEqual((order.total, self.variant.stock), (Decimal("3028.00"), 10))
        duplicate = self.client.post(
            "/en/checkout/", {**fields, "accepted_total": order.total, "stage": "confirm"}
        )
        self.assertEqual(duplicate.url, url)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(Client().get(url).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_account_order_idor_api_and_html(self):
        self.client.force_login(self.one)
        order, _, url = self.place()
        other = Client()
        other.force_login(self.two)
        self.assertEqual(other.get(url).status_code, 404)
        self.assertEqual(other.get(f"/api/v1/orders/{order.public_id}/").status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/v1/orders/{order.public_id}/").headers["Cache-Control"], "private, no-store"
        )

    def test_order_status_machine_and_cancel_restores_stock_once(self):
        order, _, _ = self.place(count=3)
        transition_order(order.pk, Order.Status.CANCELLED)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 12)
        with self.assertRaisesMessage(Exception, "This order status change is not allowed."):
            transition_order(order.pk, Order.Status.CANCELLED)
        self.assertTrue(Audit.objects.filter(action="order.cancelled").exists())

    def test_csrf_cart_staff_and_assistant(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(
            c.post("/en/cart/change/", {"variant": self.variant.pk, "quantity": 1}).status_code, 403
        )
        self.assertEqual(
            c.post("/admin/login/", {"username": self.one.email, "password": "no"}).status_code, 403
        )
        self.assertEqual(
            c.post("/api/v1/assistant/", {"message": "Hello"}, content_type="application/json").status_code, 403
        )
        c.get("/en/")
        token = c.cookies["csrftoken"].value
        self.assertEqual(
            c.post(
                "/api/v1/assistant/",
                {"message": "Hello"},
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            ).status_code,
            200,
        )

    def ask(self, text, client=None):
        return (client or self.client).post(
            "/api/v1/assistant/", {"message": text}, content_type="application/json"
        )

    def test_assistant_bilingual_price_and_order_owner(self):
        english = self.ask("show me wireless headphones").json()
        arabic = self.ask("عايز سماعات").json()
        self.assertEqual((english["language"], arabic["language"]), ("en", "ar"))
        self.assertIn("1,499.00 EGP", english["links"][0]["title"])
        self.assertIn("سماعات", arabic["links"][0]["title"])
        self.client.force_login(self.one)
        order, _, _ = self.place()
        self.assertIn("Confirmed", self.ask(f"track order {order.public_id}").json()["reply"])
        other = Client()
        other.force_login(self.two)
        self.assertNotIn("Confirmed", self.ask(f"track order {order.public_id}", other).json()["reply"])

    def test_storefront_assistant_and_suggestions_use_explicit_language(self):
        english = self.client.post(
            "/api/v1/assistant/",
            {"message": "عايز سماعات", "language": "en"},
            content_type="application/json",
        ).json()
        self.assertEqual(english["language"], "en")
        self.assertTrue(english["links"][0]["url"].startswith("/en/"))
        self.assertIn("1,499.00 EGP", english["links"][0]["title"])
        self.client.cookies["django_language"] = "en"
        response = self.client.get("/api/v1/products/?q=wave&language=ar")
        self.assertEqual(response.headers["Content-Language"], "ar")
        self.assertIn("سماعات", response.json()["results"][0]["name"])
        self.assertTrue(response.json()["results"][0]["url"].startswith("/ar/"))

    def test_storefront_language_preference_and_local_login_continuation(self):
        from urllib.parse import parse_qs, urlsplit

        client = Client(enforce_csrf_checks=True)
        sign_in = client.get("/ar/account/login/?next=/ar/account/wishlist/")
        target = sign_in.context["url_en"]
        self.assertEqual(parse_qs(urlsplit(target).query)["next"], ["/en/account/wishlist/"])
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post("/i18n/storefront/", {"language": "en", "next": target}).status_code, 403)
        response = client.post(
            "/i18n/storefront/", {"language": "en", "next": target, "csrfmiddlewaretoken": token}
        )
        self.assertEqual(response.url, target)
        self.assertEqual(response.cookies["django_language"].value, "en")
        self.assertIn("Cookie", client.get("/")["Vary"])
        self.assertEqual(client.get("/").url, "/en/")
        self.assertEqual(client.get("/ar/")["Content-Language"], "ar")
        fallback = client.post(
            "/i18n/storefront/",
            {"language": "en", "next": "https://example.invalid/", "csrfmiddlewaretoken": token},
        )
        self.assertEqual(fallback.url, "/en/")

    def test_checkout_language_switch_never_confirms(self):
        self.add()
        details = self.checkout_fields()
        unconfirmed = self.client.post("/ar/checkout/", {**details, "stage": "switch-details", "phone": ""})
        self.assertContains(unconfirmed, details["address"])
        self.assertEqual(unconfirmed.cookies["django_language"].value, "ar")
        self.assertIsNone(unconfirmed.context["quote"])
        review = self.client.post(
            "/en/checkout/", {**details, "stage": "switch-review", "accepted_total": "0.01"}
        )
        self.assertEqual(review.context["quote"]["total"], Decimal("1529.00"))
        self.assertContains(review, 'value="confirm"')
        self.assertEqual(review.cookies["django_language"].value, "en")
        self.assertEqual(Order.objects.count(), 0)

    @override_settings(AI_PROVIDER="openai", AI_API_KEY="test-only", AI_MODEL="test-model")
    def test_assistant_provider_failure_falls_back(self):
        with patch("market.assistant.build_opener") as opener:
            opener.return_value.open.side_effect = OSError
            self.assertIn("1,499.00 EGP", self.ask("headphones").json()["links"][0]["title"])
            self.assertEqual(opener.return_value.open.call_count, 2)

    def test_password_otp_is_not_bypassed_and_login_logout_work(self):
        with patch("accounts.views.secrets.randbelow", return_value=783456):
            signup = self.client.post(
                "/en/account/signup/",
                {"email": "NEW@example.test", "first_name": "Test", "last_name": "Customer"},
            )
        self.assertEqual(signup.url, "/en/account/verify/")
        self.assertIn("783456", mail.outbox[-1].body)
        register = User.objects.get(email="new@example.test")
        self.assertFalse(register.has_usable_password())
        self.assertContains(self.client.post("/en/account/verify/", {"code": "111111"}), "invalid or expired")
        self.assertRedirects(
            self.client.post("/en/account/verify/", {"code": "783456"}), "/en/account/activate/"
        )
        self.assertRedirects(
            self.client.post(
                "/en/account/activate/",
                {"new_password1": "Incredible passphrase #284", "new_password2": "Incredible passphrase #284"},
            ),
            "/en/account/",
        )
        register.refresh_from_db()
        self.assertTrue(register.email_verified)
        self.assertEqual(self.client.get("/en/account/logout/").status_code, 405)
        self.assertEqual(self.client.post("/en/account/logout/").status_code, 302)
        self.assertRedirects(
            self.client.post(
                "/en/account/login/",
                {"username": register.email.upper(), "password": "Incredible passphrase #284"},
            ),
            "/en/account/",
        )

    def test_password_reset_uses_one_time_link(self):
        self.assertEqual(self.client.post("/en/account/reset/", {"email": self.one.email}).status_code, 302)
        url = re.search(r"http://testserver(\S+)", mail.outbox[-1].body).group(1)
        confirm = self.client.get(url)
        self.assertEqual(confirm.status_code, 302)
        self.client.post(
            confirm.url,
            {"new_password1": "Unusual passphrase #472", "new_password2": "Unusual passphrase #472"},
        )
        self.one.refresh_from_db()
        self.assertTrue(self.one.check_password("Unusual passphrase #472"))
        self.assertContains(self.client.get(url), "This reset link is no longer available.")

    def test_login_rate_limit(self):
        for _ in range(10):
            self.client.post("/en/account/login/", {"username": self.one.email, "password": "incorrect"})
        self.assertEqual(
            self.client.post(
                "/en/account/login/", {"username": self.one.email, "password": "incorrect"}
            ).status_code,
            429,
        )

    def test_support_private_image_role_reply_and_notification(self):
        self.client.force_login(self.one)
        invalid = SimpleUploadedFile("not.jpg", b"not an image", content_type="image/jpeg")
        self.assertContains(
            self.client.post(
                "/en/support/", {"subject": "Private question", "body": "A question", "attachment": invalid}
            ),
            "Upload a valid JPEG",
        )
        image = BytesIO()
        Image.new("RGB", (30, 40), (5, 10, 22)).save(image, "PNG")
        valid = SimpleUploadedFile("photo-with-metadata.png", image.getvalue(), content_type="image/png")
        ticket_url = self.client.post(
            "/en/support/", {"subject": "Private question", "body": "A question", "attachment": valid}
        ).url
        ticket = Ticket.objects.get(customer=self.one)
        attachment = f"/private/ticket/{ticket.messages.first().pk}/"
        self.assertEqual(self.client.get(attachment).headers["Content-Type"], "image/jpeg")
        other = Client()
        other.force_login(self.two)
        self.assertEqual(other.get(ticket_url).status_code, 404)
        self.assertEqual(other.get(attachment).status_code, 404)
        call_command("setup_roles")
        from django.contrib.auth.models import Group

        staff = User.objects.create_user("support@example.test", is_staff=True, email_verified=True)
        staff.groups.add(Group.objects.get(name="Customer Support"))
        client = Client()
        client.force_login(staff)
        with patch("market.admin.send_support_reply.delay") as submit:
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(
                    client.post(f"/admin/support/{ticket.pk}/reply/", {"body": "Actual reply"}).status_code, 302
                )
            self.assertEqual(submit.call_count, 1)
        self.assertTrue(Notification.objects.filter(user=self.one, kind="support_reply").exists())
        self.assertContains(self.client.get(ticket_url), "Actual reply")
        self.assertEqual(client.get("/admin/accounts/user/").status_code, 403)
        self.assertEqual(client.get("/admin/market/product/add/").status_code, 403)

    def test_review_and_return_after_delivered_order(self):
        self.client.force_login(self.one)
        order, _, _ = self.place()
        item = order.lines.first()
        self.assertEqual(
            self.client.post(f"/en/returns/{order.public_id}/{item.pk}/", {"reason": "Example"}).status_code,
            404,
        )
        transition_order(order.pk, Order.Status.SHIPPED)
        transition_order(order.pk, Order.Status.DELIVERED)
        rt = self.client.post(f"/en/returns/{order.public_id}/{item.pk}/", {"reason": "Example"})
        self.assertEqual(rt.status_code, 302)
        self.assertEqual(ReturnRequest.objects.count(), 1)
        self.client.post("/en/products/wave/review/", {"rating": 5, "body": "Good product"})
        self.assertFalse(Review.objects.get().visible)

    def test_newsletter_double_opt_in_and_unsubscribe(self):
        from market.models import Newsletter

        self.client.post("/en/newsletter/", {"email": "Owner@example.test"})
        record = Newsletter.objects.get()
        self.assertFalse(record.active)
        url = f"/en/newsletter/{record.token}/confirm/"
        self.client.get(url)
        record.refresh_from_db()
        self.assertFalse(record.active)
        self.client.post(url)
        record.refresh_from_db()
        self.assertTrue(record.active)
        self.client.post(f"/en/newsletter/{record.token}/unsubscribe/")
        record.refresh_from_db()
        self.assertFalse(record.active)

    @override_settings(
        STRIPE_MODE="test", STRIPE_SECRET_KEY="sk_test_example", STRIPE_WEBHOOK_SECRET="whsec_example"
    )
    def test_stripe_hosted_create_auth_signature_amount_mode_and_event_idempotency(self):
        from types import SimpleNamespace

        self.client.force_login(self.one)
        order, _, _ = self.place(method="stripe")
        external = SimpleNamespace(id="cs_test_1", url="https://checkout.stripe.com/c/pay/test")
        with patch("market.payments.client") as sdk:
            create = sdk.return_value.v1.checkout.sessions.create
            create.return_value = external
            self.assertEqual(self.client.post(f"/en/orders/{order.public_id}/pay/").url, external.url)
            self.assertEqual(self.client.post(f"/en/orders/{order.public_id}/pay/").url, external.url)
            self.assertEqual(create.call_count, 1)
            self.assertEqual(
                create.call_args.kwargs["params"]["line_items"][0]["price_data"]["unit_amount"], 152900
            )
        self.assertEqual(Client().post(f"/en/orders/{order.public_id}/pay/").status_code, 404)
        payload = {
            "object": "event",
            "id": "evt_test_1",
            "livemode": False,
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": external.id,
                    "payment_intent": "pi_test_1",
                    "payment_status": "paid",
                    "amount_total": 1,
                    "currency": "egp",
                    "metadata": {"nile_order": str(order.public_id)},
                }
            },
        }

        def post_event(signed=True):
            body = json.dumps(payload)
            timestamp = int(time())
            sig = hmac.new(b"whsec_example", f"{timestamp}.{body}".encode(), hashlib.sha256).hexdigest()
            return self.client.post(
                "/payments/stripe/webhook/",
                body,
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE=f"t={timestamp},v1={sig if signed else 'invalid'}",
            )

        self.assertEqual(post_event(False).status_code, 400)
        self.assertEqual(post_event().status_code, 400)
        self.assertEqual(Payment.objects.get().status, Payment.Status.NEW)
        payload["data"]["object"]["amount_total"] = 152900
        self.assertEqual(post_event().status_code, 204)
        self.assertEqual(post_event().status_code, 204)
        self.assertEqual(Payment.objects.get().status, Payment.Status.PAID)
        self.assertEqual(PaymentEvent.objects.count(), 1)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CONFIRMED)

    def test_operations_dashboard_reads_real_data_without_exposing_to_customers(self):
        self.client.force_login(self.one)
        order, _, _ = self.place()
        transition_order(order.pk, Order.Status.SHIPPED)
        transition_order(order.pk, Order.Status.DELIVERED)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        admin = User.objects.create_superuser(email="ops@example.test", password="Fixture passphrase 3724!")
        c = Client()
        c.force_login(admin)
        page = c.get("/admin/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(page, "Store overview")
        self.assertContains(page, "Best sellers by delivered quantity")
        self.assertContains(page, "Wave Wireless Headphones")

    @override_settings(
        STRIPE_MODE="test", STRIPE_SECRET_KEY="sk_test_example", STRIPE_WEBHOOK_SECRET="whsec_example"
    )
    def test_never_started_payment_expiry_does_not_release_unknown_attempts(self):
        from datetime import timedelta

        from django.utils import timezone
        from market.tasks import release_unused_reservations

        unused, _, _ = self.place(method="stripe")
        uncertain, _, _ = self.place(method="stripe")
        old = timezone.now() - timedelta(minutes=35)
        Order.objects.update(created_at=old)
        Payment.objects.filter(order=uncertain).update(initializing_at=old)
        self.assertEqual(release_unused_reservations(), 1)
        self.assertEqual(release_unused_reservations(), 0)
        unused.refresh_from_db()
        uncertain.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(
            (unused.status, uncertain.status, self.variant.stock),
            (Order.Status.CANCELLED, Order.Status.PAYMENT, 11),
        )

    @override_settings(
        STRIPE_MODE="test", STRIPE_SECRET_KEY="sk_test_example", STRIPE_WEBHOOK_SECRET="whsec_example"
    )
    def test_refund_needs_separate_permission_and_provider_confirmation(self):
        from types import SimpleNamespace

        from market.payments import initiate_full_refund, process_event

        self.client.force_login(self.one)
        order, _, _ = self.place(method="stripe")
        Payment.objects.filter(order=order).update(status=Payment.Status.PAID, intent_id="pi_refund_test")
        Order.objects.filter(pk=order.pk).update(status=Order.Status.DELIVERED)
        ReturnRequest.objects.create(
            item=order.lines.first(), reason="Example", status=ReturnRequest.Status.RECEIVED
        )
        with self.assertRaisesMessage(Exception, "full card refund"):
            initiate_full_refund(order.pk, self.one)
        admin = User.objects.create_superuser(email="refund@example.test")
        with patch("market.payments.client") as sdk:
            refund_create = sdk.return_value.v1.refunds.create
            refund_create.return_value = SimpleNamespace(id="re_test")
            record = initiate_full_refund(order.pk, admin)
            self.assertEqual(record.state, "pending")
            self.assertEqual(initiate_full_refund(order.pk, admin).provider_id, "re_test")
            self.assertEqual(refund_create.call_count, 1)
        event = {
            "id": "evt_refund",
            "type": "refund.updated",
            "livemode": False,
            "data": {
                "object": {
                    "id": "re_test",
                    "amount": 152900,
                    "status": "succeeded",
                    "currency": "egp",
                    "payment_intent": "pi_refund_test",
                }
            },
        }
        self.assertTrue(process_event(event))
        self.assertFalse(process_event(event))
        record.refresh_from_db()
        self.assertEqual(record.state, "succeeded")
        self.assertEqual(Payment.objects.get(order=order).status, Payment.Status.REFUNDED)
