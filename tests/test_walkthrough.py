from datetime import timedelta
from uuid import uuid4

from accounts.models import User, WalkthroughStaffChallenge
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import resolve
from django.utils import timezone
from market import video_demo
from market.admin import site
from market.middleware import WalkthroughLoopback
from market.models import Order, Product
from market.services import WALKTHROUGH_PHONE, catalog, create_order


class WalkthroughIsolation(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_fixture_requires_dedicated_mode_and_is_hidden_from_normal_catalog(self):
        with self.assertRaises(CommandError):
            call_command("seed_walkthrough", verbosity=0)
        with override_settings(VIDEO_DEMO=True):
            call_command("seed_walkthrough", verbosity=0)
            self.assertEqual(catalog({}).get(slug=WALKTHROUGH_PHONE).currency, "USD")
        self.assertTrue(Product.objects.filter(slug=WALKTHROUGH_PHONE).exists())
        self.assertFalse(catalog({}).filter(slug=WALKTHROUGH_PHONE).exists())
        self.assertNotEqual(resolve("/admin/demo-verify/").url_name, "video_verify_staff")

    @override_settings(VIDEO_DEMO=True)
    def test_demo_blocks_booking_at_service_boundary(self):
        with self.assertRaisesMessage(ValidationError, "does not place orders"):
            create_order(self.factory.post("/en/checkout/"), {}, stripe_enabled=True)
        self.assertFalse(Order.objects.exists())

    @override_settings(WALKTHROUGH_BIND="127.0.0.1:8876", ALLOWED_HOSTS=["127.0.0.1"])
    def test_walkthrough_requires_direct_ipv4_loopback_and_exact_host(self):
        handler = WalkthroughLoopback(lambda request: HttpResponse("allowed"))
        for host, metadata, status in (
            ("127.0.0.1:8876", {}, 200),
            ("127.0.0.1:8877", {}, 404),
            ("testserver", {}, 404),
            ("127.0.0.1:8876", {"REMOTE_ADDR": "192.0.2.1"}, 404),
            ("127.0.0.1:8876", {"HTTP_X_FORWARDED_PROTO": "https"}, 404),
            ("127.0.0.1:8876", {"HTTP_FORWARDED": "proto=https"}, 404),
        ):
            with self.subTest(host=host, metadata=metadata):
                self.assertEqual(handler(self.factory.get("/", HTTP_HOST=host, **metadata)).status_code, status)

    @override_settings(VIDEO_DEMO=True)
    def test_staff_requires_proof_and_expired_or_locked_code_cannot_log_in(self):
        staff = User.objects.create_superuser(email="staff@example.test")
        nonce = uuid4()
        request = self.factory.post("/admin/demo-verify/", {"code": "123456"})
        SessionMiddleware(lambda request: None).process_request(request)
        request.user = staff
        self.assertFalse(site.has_permission(request))
        challenge = WalkthroughStaffChallenge.objects.create(
            user=staff,
            nonce=nonce,
            digest=video_demo.digest(staff, nonce, "123456"),
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        for expires_at, attempts in ((challenge.expires_at, 0), (timezone.now() + timedelta(minutes=1), 5)):
            with self.subTest(attempts=attempts):
                WalkthroughStaffChallenge.objects.filter(pk=challenge.pk).update(
                    expires_at=expires_at, attempts=attempts
                )
                request.session["walkthrough_challenge"] = str(nonce)
                self.assertEqual(video_demo.staff_verify(request).url, "/admin/login/")
                self.assertNotIn("walkthrough_staff", request.session)
                self.assertNotIn("walkthrough_challenge", request.session)
