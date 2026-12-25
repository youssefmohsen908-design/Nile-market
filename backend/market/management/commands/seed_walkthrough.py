"""Seed the sample catalog seen in the desktop walkthrough."""

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from market.models import Category, Department, Product, StoreSettings, Variant
from market.services import WALKTHROUGH_PHONE


class Command(BaseCommand):
    help = "Seed the isolated local walkthrough database. No staff credentials are provisioned."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.VIDEO_DEMO:
            raise CommandError("The dedicated local walkthrough environment is required.")
        call_command("seed_reference", stdout=self.stdout)
        StoreSettings.objects.filter(pk=1).update(
            announcement_en="LOCAL DEMO  •  Sample inventory and pricing  ·  No live transactions",
            announcement_ar="عرض محلي • مخزون وأسعار توضيحية • لا توجد معاملات فعلية",
            cod_enabled=False,
        )
        category, _ = Category.objects.get_or_create(
            slug="phones",
            defaults={
                "name_en": "Smartphones",
                "name_ar": "الهواتف الذكية",
                "department": Department.objects.get(slug="electronics"),
            },
        )
        product, _ = Product.objects.get_or_create(
            slug=WALKTHROUGH_PHONE,
            defaults={
                "category": category,
                "name_en": "iPhone 18 Pro Max",
                "name_ar": "آيفون 18 برو ماكس",
                "description_en": "Illustrative concept listing for the Nile Market demo. Choose Silver, Midnight, "
                "or Burgundy. This is not an official product announcement or a live offer.",
                "description_ar": "منتج تصوري للعرض فقط وليس عرضًا للبيع أو إعلانًا رسميًا.",
                "price": "1299.00",
                "currency": "USD",
                "position": 0,
                "reference": True,
                "reference_image": "market/img/demo/phone-silver.svg",
            },
        )
        if not product.reference or product.currency != "USD":
            raise CommandError("The demo slug is already in use; reset the isolated walkthrough database.")
        for color, arabic in [("Silver", "فضي"), ("Midnight", "ليلي"), ("Burgundy", "عنابي")]:
            Variant.objects.get_or_create(
                sku=f"DEMO-PHONE-{color.upper()}",
                defaults={"product": product, "name_en": color, "name_ar": arabic, "stock": 20},
            )
        self.stdout.write(self.style.SUCCESS("Walkthrough catalog ready. Create staff separately."))
