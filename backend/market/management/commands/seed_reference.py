import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from market.models import Banner, Category, Delivery, Department, Product, StoreSettings, Variant


class Command(BaseCommand):
    help = "Create the private reference catalog in development only; never use it as commercial inventory."

    @transaction.atomic
    def handle(self, *args, **options):
        if settings.PRODUCTION:
            raise CommandError("Reference seeding is disabled in production.")
        departments = {}
        for index, row in enumerate([("electronics", "Electronics", "الإلكترونيات")], 1):
            departments[row[0]], _ = Department.objects.get_or_create(
                slug=row[0], defaults={"name_en": row[1], "name_ar": row[2], "position": index}
            )
        categories = {}
        for slug, en, ar in [
            ("headphones", "Headphones", "سماعات رأس"),
            ("earbuds", "Earbuds", "سماعات أذن"),
            ("smartwatches", "Smartwatches", "ساعات ذكية"),
            ("speakers", "Speakers", "مكبرات صوت"),
        ]:
            categories[slug], _ = Category.objects.get_or_create(
                slug=slug, defaults={"name_en": en, "name_ar": ar, "department": departments["electronics"]}
            )
        path = Path(__file__).resolve().parents[2] / "catalog_reference.json"
        for position, row in enumerate(json.loads(path.read_text(encoding="utf-8")), 1):
            product, created = Product.objects.get_or_create(
                slug=row["slug"],
                defaults={
                    "name_en": row["name_en"],
                    "name_ar": row["name_ar"],
                    "price": row["price"],
                    "currency": row["currency"],
                    "category": categories[row["category"]],
                    "featured": row["featured"],
                    "reference": True,
                    "position": position,
                    "reference_image": f"market/img/{row['asset']}",
                },
            )
            if created:
                Variant.objects.create(
                    product=product,
                    sku=f"NILE-{row['slug'].upper()}",
                    stock=20,
                    name_en="Standard",
                    name_ar="قياسي",
                )
        demo_path = path.with_name("demo_catalog.json")
        for index, (dep_slug, dep_en, dep_ar, cat_slug, cat_en, cat_ar, entries) in enumerate(
            json.loads(demo_path.read_text(encoding="utf-8")), 2
        ):
            dept, _ = Department.objects.get_or_create(
                slug=dep_slug, defaults={"name_en": dep_en, "name_ar": dep_ar, "position": index}
            )
            cat, _ = Category.objects.get_or_create(
                slug=cat_slug, defaults={"name_en": cat_en, "name_ar": cat_ar, "department": dept}
            )
            for internal, (slug, english, arabic, value, art) in enumerate(entries, 1):
                product, created = Product.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "name_en": english,
                        "name_ar": arabic,
                        "price": value,
                        "category": cat,
                        "reference": True,
                        "position": index * 10 + internal,
                        "reference_image": f"market/img/demo/{art}.svg",
                    },
                )
                if created:
                    Variant.objects.create(
                        product=product,
                        sku=f"DEMO-{slug.upper()}",
                        stock=20,
                        name_en="Standard",
                        name_ar="قياسي",
                    )
        StoreSettings.objects.get_or_create(pk=1, defaults={"cod_enabled": True, "return_days": 14})
        Delivery.objects.get_or_create(
            slug="local-dev",
            defaults={
                "name_en": "Standard delivery (test only)",
                "name_ar": "التوصيل العادي (للاختبار فقط)",
                "fee": "30.00",
                "enabled": True,
            },
        )
        Banner.objects.get_or_create(
            position=0,
            defaults={
                "name_en": "Find your\neveryday favorites.",
                "name_ar": "اكتشف مفضلاتك اليومية.",
                "body_en": "From the latest tech to home essentials, find it all in one place.",
                "body_ar": "من أحدث التقنيات إلى أساسيات المنزل، كل ما تحتاجه في مكان واحد.",
                "department": departments["electronics"],
            },
        )
        self.stdout.write(
            self.style.SUCCESS("Reference catalog created without overwriting existing products.")
        )
