from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

CATALOG = ["department", "category", "brand", "product", "productimage", "variant", "banner", "page", "coupon"]
ORDER_VIEW = ["order", "orderline", "payment", "paymentevent", "refund", "returnrequest"]
SUPPORT = ["ticket", "ticketmessage", "returnrequest"]


def for_models(models, verbs):
    return {f"{verb}_{name}" for name in models for verb in verbs}


class Command(BaseCommand):
    help = (
        "Create or synchronize exact staff permission groups. Super Admin is Django is_superuser, not a group."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        all_staff = (
            for_models(CATALOG + ["delivery", "storesettings"], ["view", "add", "change"])
            | for_models(ORDER_VIEW + SUPPORT + ["review", "audit", "notification", "aimessage"], ["view"])
            | {"change_order", "change_returnrequest", "change_ticket", "add_ticketmessage", "change_review"}
        )
        roles = {
            "Admin": all_staff,
            "Product Manager": for_models(CATALOG, ["view", "add", "change"]),
            "Order Manager": for_models(ORDER_VIEW, ["view"]) | {"change_order", "change_returnrequest"},
            "Customer Support": for_models(SUPPORT, ["view"]) | {"change_ticket", "add_ticketmessage"},
            "Read-only Analyst": for_models(["product", "category", "variant"], ["view"]),
            "Refund Approver": {
                "process_refunds",
                "view_order",
                "view_orderline",
                "view_payment",
                "view_refund",
            },
        }
        for name, codes in roles.items():
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.set(
                Permission.objects.filter(content_type__app_label="market", codename__in=codes)
            )
        self.stdout.write(self.style.SUCCESS("Least-privilege roles synchronized."))
