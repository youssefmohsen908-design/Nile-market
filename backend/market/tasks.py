from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import override

from .models import AIMessage, Notification


@shared_task(autoretry_for=(OSError,), retry_backoff=True, retry_kwargs={"max_retries": 4})
def send_support_reply(notification_id, language):
    row = Notification.objects.select_related("user").filter(pk=notification_id, kind="support_reply").first()
    if not row or not settings.MAIL_READY or not row.user.support_updates:
        return
    with override(language if language in {"ar", "en"} else "ar"):
        send_mail(
            _("New reply from Nile Market support"),
            _("Sign in to your Nile Market account to read the reply.") + "\n" + settings.SITE_URL,
            settings.DEFAULT_FROM_EMAIL,
            [row.user.email],
        )


@shared_task
def clean_operational_history():
    AIMessage.objects.filter(created_at__lt=timezone.now() - timedelta(days=30)).delete()


@shared_task
def release_unused_reservations():
    from django.db import transaction

    from .models import Audit, Order, Payment
    from .services import _release_stock

    expired = (
        Payment.objects.filter(
            initializing_at__isnull=True,
            session_id__isnull=True,
            status=Payment.Status.NEW,
            order__created_at__lt=timezone.now() - timedelta(minutes=30),
        )
        .order_by("pk")
        .values_list("pk", flat=True)[:300]
    )
    released = 0
    for payment_id in list(expired):
        with transaction.atomic():
            payment = (
                Payment.objects.select_for_update(skip_locked=True)
                .filter(
                    pk=payment_id,
                    initializing_at__isnull=True,
                    session_id__isnull=True,
                    status=Payment.Status.NEW,
                )
                .first()
            )
            if not payment:
                continue
            order = Order.objects.select_for_update().get(pk=payment.order_id)
            if order.status != Order.Status.PAYMENT:
                continue
            _release_stock(order)
            order.status = Order.Status.CANCELLED
            order.save(update_fields=["status", "updated_at"])
            payment.status = Payment.Status.EXPIRED
            payment.save(update_fields=["status", "updated_at"])
            Audit.objects.create(action="payment.reserve_expired", object_id=order.public_id)
            released += 1
    return released
