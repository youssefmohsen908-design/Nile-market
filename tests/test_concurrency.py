from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import close_old_connections, connections
from django.test import TransactionTestCase
from django.utils.translation import override
from market.models import (
    Category,
    Delivery,
    Department,
    Order,
    Payment,
    PaymentEvent,
    Product,
    StoreSettings,
    Variant,
)
from market.payments import process_event
from market.services import create_order


class PostgreSQLConcurrencyTests(TransactionTestCase):
    def setUp(self):
        dept = Department.objects.create(name_en="Electronics", name_ar="إلكترونيات", slug="electronics")
        category = Category.objects.create(
            name_en="Headphones", name_ar="سماعات", slug="audio", department=dept
        )
        product = Product.objects.create(
            name_en="Wave", name_ar="ويف", slug="wave", category=category, price="1499.00"
        )
        self.variant = Variant.objects.create(sku="ONLY", product=product, stock=5)
        self.delivery = Delivery.objects.create(
            name_en="Standard", name_ar="العادي", slug="standard", fee="30.00", enabled=True
        )
        StoreSettings.objects.create(cod_enabled=True)

    def fake_checkout(self, key):
        request = SimpleNamespace(
            user=AnonymousUser(), session={"checkout_keys": [str(key)], "cart": {str(self.variant.pk): 1}}
        )
        data = {
            "key": key,
            "customer_name": "Example Customer",
            "email": "buyer@example.test",
            "address": "Example Street",
            "phone": "01000000000",
            "city": "Cairo",
            "region": "Cairo",
            "method": "cod",
            "delivery": self.delivery,
            "accepted_total": Decimal("1529.00"),
        }
        return request, data

    def parallel(self, workers, function):
        barrier = Barrier(workers)

        def run(index):
            close_old_connections()
            try:
                barrier.wait(timeout=15)
                with override("en"):
                    return function(index)
            finally:
                connections.close_all()

        start = perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(run, range(workers)))
        return results, perf_counter() - start

    def test_24_competing_checkouts_cannot_oversell_five_units(self):
        def place_one(_index):
            request, data = self.fake_checkout(uuid4())
            try:
                return create_order(request, data)[1]
            except ValidationError as exc:
                self.assertIn("no longer available", exc.messages[0])
                return False

        results, elapsed = self.parallel(24, place_one)
        self.variant.refresh_from_db()
        self.assertEqual(sum(results), 5)
        self.assertEqual(Order.objects.count(), 5)
        self.assertEqual(self.variant.stock, 0)
        print(f"Concurrency: 24 buyers / 5 units, 5 accepted, 19 rejected, {elapsed:.3f}s wall clock")

    def test_16_duplicate_order_attempts_create_one_order(self):
        key = uuid4()
        results, elapsed = self.parallel(16, lambda _: create_order(*self.fake_checkout(key))[1])
        self.variant.refresh_from_db()
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.variant.stock, 4)
        self.assertEqual(Order.objects.count(), 1)
        print(f"Concurrency: 16 same-key checkouts, one order, {elapsed:.3f}s wall clock")

    def test_16_concurrent_provider_events_create_one_confirmation(self):
        request, data = self.fake_checkout(uuid4())
        data["method"] = "stripe"
        order, _ = create_order(request, data, stripe_enabled=True)
        event = {
            "id": "evt_repeated",
            "livemode": False,
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_reference",
                    "payment_intent": "pi_reference",
                    "payment_status": "paid",
                    "amount_total": 152900,
                    "currency": "egp",
                    "metadata": {"nile_order": str(order.public_id)},
                }
            },
        }
        results, elapsed = self.parallel(16, lambda _: process_event(event))
        self.assertEqual(sum(results), 1)
        self.assertEqual(PaymentEvent.objects.count(), 1)
        self.assertEqual(Payment.objects.get(order=order).status, Payment.Status.PAID)
        print(f"Concurrency: 16 same-id provider events, one confirmation, {elapsed:.3f}s wall clock")
