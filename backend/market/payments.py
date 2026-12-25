from datetime import timedelta
from urllib.parse import urlsplit

import stripe
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Audit, Order, Payment, PaymentEvent, Refund
from .services import _release_stock


def client():
    return stripe.StripeClient(
        settings.STRIPE_SECRET_KEY, max_network_retries=1, http_client=stripe.RequestsClient(timeout=7)
    )


def hosted_session(payment):
    order = payment.order
    if (
        settings.STRIPE_MODE == "off"
        or payment.status != Payment.Status.NEW
        or payment.stripe_test != (settings.STRIPE_MODE == "test")
    ):
        raise ValidationError(_("Card checkout is unavailable for this order."))
    if payment.checkout_url:
        return payment.checkout_url
    with transaction.atomic():
        guard = Payment.objects.select_for_update().get(pk=payment.pk)
        if guard.status != Payment.Status.NEW or (
            guard.initializing_at is None and order.created_at <= timezone.now() - timedelta(minutes=30)
        ):
            raise ValidationError(_("Card checkout is unavailable for this order."))
        if guard.checkout_url:
            return guard.checkout_url
        if guard.initializing_at is None:
            guard.initializing_at = timezone.now()
            guard.save(update_fields=["initializing_at"])
        elif guard.initializing_at <= timezone.now() - timedelta(hours=12):
            # Never replay a create past the local retry window. Reconcile with Stripe first.
            raise ValidationError(_("Card checkout is unavailable for this order."))
    return_url = settings.SITE_URL + reverse("order_detail", kwargs={"order_id": order.public_id})
    new = client().v1.checkout.sessions.create(
        params={
            "mode": "payment",
            "expires_at": int((guard.initializing_at + timedelta(hours=2)).timestamp()),
            "payment_method_types": ["card"],
            "success_url": return_url,
            "cancel_url": return_url,
            "customer_email": order.email,
            "client_reference_id": str(order.public_id),
            "metadata": {"nile_order": str(order.public_id)},
            "line_items": [
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": order.currency.lower(),
                        "unit_amount": int(order.total * 100),
                        "product_data": {"name": f"Nile Market order {str(order.public_id)[:8]}"},
                    },
                }
            ],
        },
        options={"idempotency_key": f"nile-checkout-{order.public_id}"},
    )
    url = urlsplit(new.url)
    if url.scheme != "https" or url.hostname != "checkout.stripe.com" or url.username:
        raise ValidationError(_("Card checkout is unavailable for this order."))
    with transaction.atomic():
        locked = Payment.objects.select_for_update().get(pk=payment.pk)
        if locked.status != Payment.Status.NEW or (locked.session_id and locked.session_id != new.id):
            raise ValidationError(_("Card checkout is unavailable for this order."))
        locked.session_id = new.id
        locked.checkout_url = new.url
        locked.save(update_fields=["session_id", "checkout_url", "updated_at"])
    return new.url


def verified_event(payload, signature):
    if settings.STRIPE_MODE == "off":
        raise ValueError("Stripe is disabled")
    return stripe.Webhook.construct_event(payload, signature, settings.STRIPE_WEBHOOK_SECRET).to_dict()


@transaction.atomic
def process_event(event):
    kind = event["type"]
    obj = event["data"]["object"]
    if kind not in {
        "checkout.session.completed",
        "checkout.session.expired",
        "refund.updated",
        "refund.created",
    }:
        return False
    if kind.startswith("refund."):
        return _sync_refund_event(event, obj)
    public_id = (obj.get("metadata") or {}).get("nile_order")
    if not public_id or not obj.get("id"):
        return False
    payment = (
        Payment.objects.select_for_update(of=("self",))
        .select_related("order")
        .filter(order__public_id=public_id)
        .first()
    )
    if not payment:
        return False
    if event.get("livemode") is not (not payment.stripe_test) or (
        payment.session_id and payment.session_id != obj["id"]
    ):
        raise ValidationError("Unexpected payment mode or checkout session")
    if PaymentEvent.objects.filter(event_id=event["id"]).exists():
        return False
    order = Order.objects.select_for_update().get(pk=payment.order_id)
    if kind == "checkout.session.completed":
        if obj.get("payment_status") != "paid" or not obj.get("payment_intent"):
            return False
        if obj.get("amount_total") != int(order.total * 100) or obj.get("currency") != order.currency.lower():
            raise ValidationError("Unexpected payment amount or currency")
        if payment.status != Payment.Status.NEW or order.status != Order.Status.PAYMENT:
            return False
        payment.status, order.status = Payment.Status.PAID, Order.Status.CONFIRMED
        payment.intent_id = obj["payment_intent"]
    elif payment.status == Payment.Status.NEW and order.status == Order.Status.PAYMENT:
        payment.status, order.status = Payment.Status.EXPIRED, Order.Status.CANCELLED
        _release_stock(order)
    else:
        return False
    payment.session_id = obj["id"]
    payment.checkout_url = ""
    payment.save()
    order.save(update_fields=["status", "updated_at"])
    PaymentEvent.objects.create(event_id=event["id"], payment=payment, kind=kind)
    Audit.objects.create(action=f"payment.{payment.status}", object_id=order.public_id)
    return True


def _sync_refund_event(event, obj):
    if not obj.get("id"):
        return False
    refund = (
        Refund.objects.select_for_update(of=("self",))
        .select_related("order__payment")
        .filter(provider_id=obj.get("id"))
        .first()
    )
    if not refund:
        # A provider event can race the HTTP response saving provider_id. Match only explicit metadata and original intent.
        key = (obj.get("metadata") or {}).get("nile_order")
        if not key or not obj.get("payment_intent"):
            return False
        refund = (
            Refund.objects.select_for_update(of=("self",))
            .select_related("order__payment")
            .filter(order__public_id=key, order__payment__intent_id=obj["payment_intent"])
            .first()
        )
    if not refund:
        return False
    payment = Payment.objects.select_for_update().get(order=refund.order)
    if (
        not obj.get("id")
        or refund.provider_id not in {None, obj["id"]}
        or (
            event.get("livemode") is not (not payment.stripe_test)
            or obj.get("amount") != int(refund.amount * 100)
            or obj.get("currency") != refund.order.currency.lower()
        )
    ):
        raise ValidationError("Unexpected refund event")
    if PaymentEvent.objects.filter(event_id=event["id"]).exists():
        return False
    if refund.state in {"succeeded", "failed", "canceled"}:
        return False
    refund.provider_id = obj["id"]
    refund.state = obj.get("status", "pending")
    refund.save()
    if refund.state == "succeeded":
        payment.status = Payment.Status.REFUNDED
        payment.save(update_fields=["status", "updated_at"])
    PaymentEvent.objects.create(event_id=event["id"], payment=payment, kind=event["type"])
    Audit.objects.create(action=f"refund.{refund.state}", object_id=refund.order.public_id)
    return True


def initiate_full_refund(order_id, actor):
    from .models import ReturnRequest

    with transaction.atomic():
        payment = Payment.objects.select_for_update(of=("self",)).select_related("order").get(order_id=order_id)
        order = payment.order
        if (
            not actor.has_perm("market.process_refunds")
            or settings.STRIPE_MODE == "off"
            or payment.stripe_test != (settings.STRIPE_MODE == "test")
            or payment.status != Payment.Status.PAID
            or not payment.intent_id
            or Order.Status.DELIVERED != order.status
            or order.lines.exclude(return_request__status=ReturnRequest.Status.RECEIVED).exists()
        ):
            raise ValidationError(
                _("A full card refund needs a paid order with all items received as returns.")
            )
        refund, _created = Refund.objects.get_or_create(order=order, defaults={"amount": order.total})
        if refund.provider_id or refund.state != "pending":
            return refund
        if refund.created_at < timezone.now() - timedelta(hours=12):
            raise ValidationError(_("This refund needs provider reconciliation before retrying."))
        Audit.objects.create(actor=actor, action="refund.requested", object_id=order.public_id)
    external = client().v1.refunds.create(
        params={
            "payment_intent": payment.intent_id,
            "amount": int(refund.amount * 100),
            "metadata": {"nile_order": str(order.public_id)},
        },
        options={"idempotency_key": f"nile-refund-{order.public_id}"},
    )
    # Show confirmed status only from signed asynchronous provider events. This response links the refund id.
    Refund.objects.filter(pk=refund.pk, provider_id__isnull=True).update(provider_id=external.id)
    return Refund.objects.get(pk=refund.pk)
