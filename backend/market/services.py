from collections import Counter
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.db.models import Avg, Count, Exists, OuterRef, Q
from django.utils import timezone
from django.utils.translation import gettext as _
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import (
    Audit,
    Cart,
    CartLine,
    Coupon,
    Delivery,
    Notification,
    Order,
    OrderLine,
    Payment,
    Product,
    StoreSettings,
    Variant,
)

CENT = Decimal("0.01")
MAX_CART_LINES = 60
WALKTHROUGH_PHONE = "iphone-18-pro-max-demo"


def catalog(params):
    variants = Variant.objects.filter(product=OuterRef("pk"), enabled=True, stock__gt=0)
    qs = (
        Product.objects.filter(active=True)
        .select_related("category", "category__department", "brand")
        .prefetch_related("images", "variants")
        .annotate(available=Exists(variants), rating=Avg("reviews__rating", filter=Q(reviews__visible=True)))
    )
    if _production():
        qs = qs.filter(reference=False)
    if not settings.VIDEO_DEMO:
        qs = qs.exclude(slug=WALKTHROUGH_PHONE)
    query = params.get("q", "").strip()[:100]
    if query:
        for word in query.split()[:8]:
            sku_match = Variant.objects.filter(product=OuterRef("pk"), enabled=True, sku__icontains=word)
            qs = qs.filter(
                Q(name_en__icontains=word)
                | Q(name_ar__icontains=word)
                | Q(category__name_en__icontains=word)
                | Q(category__name_ar__icontains=word)
                | Q(brand__name_en__icontains=word)
                | Q(brand__name_ar__icontains=word)
                | Exists(sku_match)
            )
    for name, column in [("department", "category__department__slug"), ("brand", "brand__slug")]:
        if params.get(name):
            qs = qs.filter(**{column: params[name][:80]})
    categories = params.getlist("category") if hasattr(params, "getlist") else [params.get("category")]
    if any(categories):
        qs = qs.filter(category__slug__in=[slug[:80] for slug in categories[:20] if slug])
    for arg, op, field, maximum in [
        ("min", "gte", "price", 1e10),
        ("max", "lte", "price", 1e10),
        ("rating", "gte", "rating", 5),
    ]:
        raw = params.get(arg, "")
        if not raw:
            continue
        try:
            if len(raw) > 16:
                raise InvalidOperation
            number = Decimal(raw)
            if not number.is_finite() or not 0 <= number <= maximum:
                raise InvalidOperation
            qs = qs.filter(**{f"{field}__{op}": number})
        except (InvalidOperation, ValueError):
            raise ValidationError(_("Enter a valid price or rating.")) from None
    if params.get("stock") == "1":
        qs = qs.filter(available=True)
    if params.get("sale") == "1":
        qs = qs.filter(previous_price__isnull=False)
    order = params.get("sort")
    if order == "popular":
        qs = qs.annotate(
            sales=Count(
                "variants__orderline",
                distinct=True,
                filter=Q(variants__orderline__order__status=Order.Status.DELIVERED),
            )
        )
    return qs.order_by(
        *{
            "new": ["-created_at"],
            "price": ["price"],
            "price-desc": ["-price"],
            "rating": [models_rating_order()],
            "popular": ["-sales"],
        }.get(order, ["position", "-featured"]),
        "pk",
    )


def models_rating_order():
    from django.db.models import F

    return F("rating").desc(nulls_last=True)


def stock_query(ids):
    return Variant.objects.filter(pk__in=ids).select_related("product").order_by("pk")


def cart_values(request):
    if request.user.is_authenticated:
        return dict(CartLine.objects.filter(cart__user=request.user).values_list("variant_id", "quantity"))
    return {int(k): int(v) for k, v in request.session.get("cart", {}).items()}


def snapshot(values):
    return [(variant, values[variant.pk]) for variant in stock_query(values)]


@transaction.atomic
def change_cart(request, variant_id, quantity, append=False):
    cart = None
    if request.user.is_authenticated:
        cart, _created = Cart.objects.get_or_create(user=request.user)
        Cart.objects.select_for_update().get(pk=cart.pk)
    values = cart_values(request)
    if quantity == 0:
        values.pop(variant_id, None)
        if cart:
            CartLine.objects.filter(cart=cart, variant_id=variant_id).delete()
    else:
        variant = stock_query([variant_id]).filter(enabled=True, product__active=True).first()
        if (
            not variant
            or (_production() and variant.product.reference)
            or (variant.product.slug == WALKTHROUGH_PHONE and not settings.VIDEO_DEMO)
        ):
            raise ValidationError(_("This item is unavailable."))
        if settings.VIDEO_DEMO and any(
            other.product.currency != variant.product.currency for other in stock_query(values)
        ):
            raise ValidationError(_("Remove items in another currency before adding this item."))
        quantity = quantity + values.get(variant_id, 0) if append else quantity
        if quantity < 1 or quantity > min(variant.stock, 99):
            raise ValidationError(_("That quantity is not available."))
        if variant_id not in values and len(values) >= MAX_CART_LINES:
            raise ValidationError(_("Your cart has reached its item limit."))
        values[variant_id] = quantity
        if cart:
            CartLine.objects.update_or_create(cart=cart, variant_id=variant_id, defaults={"quantity": quantity})
    if not cart:
        request.session["cart"] = {str(k): v for k, v in values.items()}
    return values


@transaction.atomic
def merge_cart(request):
    guest = {int(k): int(v) for k, v in request.session.get("cart", {}).items()}
    if not guest:
        return
    cart, _created = Cart.objects.get_or_create(user=request.user)
    Cart.objects.select_for_update().get(pk=cart.pk)
    existing = cart_values(request)
    for variant in stock_query(guest).filter(enabled=True, product__active=True):
        if variant.pk not in existing and len(existing) >= MAX_CART_LINES:
            continue
        qty = min(99, variant.stock, existing.get(variant.pk, 0) + guest[variant.pk])
        if qty:
            CartLine.objects.update_or_create(cart=cart, variant=variant, defaults={"quantity": qty})
            existing[variant.pk] = qty
    request.session.pop("cart", None)


def totals(items, delivery, coupon_code, store):
    subtotal = sum((v.product.price * qty for v, qty in items), start=Decimal(0))
    discount = Decimal(0)
    code = coupon_code.strip().upper()
    if code:
        coupon = (
            Coupon.objects.filter(code=code, enabled=True)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
            .first()
        )
        if coupon is None:
            raise ValidationError(_("This coupon is not available."))
        discount = (subtotal * coupon.percent / Decimal(100)).quantize(CENT, ROUND_HALF_UP)
    shipping = delivery.fee
    if subtotal * 2 + shipping * 2 > Decimal("9999999999.99"):
        raise ValidationError(_("The order exceeds the supported amount. Contact support."))
    tax = (
        Decimal(0)
        if store.prices_include_tax
        else ((subtotal - discount + shipping) * store.tax_rate / Decimal(100)).quantize(CENT, ROUND_HALF_UP)
    )
    return {
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "tax": tax,
        "total": subtotal - discount + shipping + tax,
        "currency": "EGP",
        "coupon_code": code,
    }


@transaction.atomic
def create_order(request, data, *, stripe_enabled=False):
    if settings.VIDEO_DEMO:
        raise ValidationError(_("The walkthrough does not place orders."))
    user = request.user if request.user.is_authenticated else None
    key = data["key"]
    # Serialize only retries of the same checkout key, not unrelated checkouts.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [int.from_bytes(key.bytes[:8], "big", signed=True)])
    store = StoreSettings.objects.filter(pk=1).first()
    if not store:
        raise ValidationError(_("Checkout has not been configured."))
    existing = Order.objects.filter(idempotency_key=key).first()
    if existing:
        if (user and existing.user_id == user.pk) or (
            not user
            and str(key) in request.session.get("guest_keys", []) + request.session.get("checkout_keys", [])
        ):
            return existing, False
        raise ValidationError(_("This checkout has expired."))
    if str(key) not in request.session.get("checkout_keys", []):
        raise ValidationError(_("This checkout has expired."))
    method = data["method"]
    if (
        method == Order.Method.COD
        and not store.cod_enabled
        or method == Order.Method.STRIPE
        and not stripe_enabled
    ):
        raise ValidationError(_("This payment method is unavailable."))
    cart = None
    if user:
        cart, _created = Cart.objects.get_or_create(user=user)
        Cart.objects.select_for_update().get(pk=cart.pk)
    values = cart_values(request)
    if not values:
        raise ValidationError(_("Your cart is empty."))
    items = [(v, values[v.pk]) for v in stock_query(values).select_for_update(of=("self", "product"))]
    if len(items) != len(values) or any(
        not v.enabled
        or not v.product.active
        or v.product.currency != "EGP"
        or v.product.reference
        and _production()
        or qty < 1
        or qty > min(v.stock, 99)
        for v, qty in items
    ):
        raise ValidationError(_("Some items are no longer available in the requested quantities."))
    delivery = Delivery.objects.filter(pk=data["delivery"].pk, enabled=True).first()
    if not delivery:
        raise ValidationError(_("This delivery method is unavailable."))
    regions = {value.strip().casefold() for value in delivery.regions.split(",") if value.strip()}
    if regions and data["region"].casefold() not in regions:
        raise ValidationError(_("This delivery method does not cover that region."))
    amounts = totals(items, delivery, data.get("coupon", ""), store)
    if data.get("accepted_total") != amounts["total"]:
        raise ValidationError(_("The total changed. Review the order before confirming."))
    order = Order.objects.create(
        user=user,
        idempotency_key=key,
        method=method,
        status=Order.Status.PAYMENT if method == Order.Method.STRIPE else Order.Status.CONFIRMED,
        delivery_name=delivery.name_en,
        **amounts,
        **{field: data[field] for field in ("customer_name", "email", "phone", "address", "city", "region")},
    )
    OrderLine.objects.bulk_create(
        [
            OrderLine(
                order=order,
                variant=v,
                sku=v.sku,
                unit_price=v.product.price,
                name_en=v.product.name_en,
                name_ar=v.product.name_ar,
                quantity=qty,
            )
            for v, qty in items
        ]
    )
    for variant, qty in items:
        variant.stock -= qty
    Variant.objects.bulk_update([v for v, _qty in items], ["stock"])
    if method == Order.Method.STRIPE:
        Payment.objects.create(order=order, stripe_test=settings.STRIPE_MODE != "live")
    if cart:
        cart.lines.all().delete()
    else:
        keys = request.session.get("guest_keys", [])
        request.session["guest_keys"] = [*keys[-19:], str(key)]
        request.session.pop("cart", None)
    Audit.objects.create(actor=user, action="order.created", object_id=order.public_id)
    return order, True


def _production():
    from django.conf import settings

    return settings.PRODUCTION


def _release_stock(order):
    quantities = Counter()
    for variant_id, quantity in order.lines.values_list("variant_id", "quantity"):
        quantities[variant_id] += quantity
    variants = list(Variant.objects.filter(pk__in=quantities).order_by("pk").select_for_update())
    for variant in variants:
        variant.stock += quantities[variant.pk]
    Variant.objects.bulk_update(variants, ["stock"])


@transaction.atomic
def transition_order(order_id, next_status, actor=None):
    order = Order.objects.select_for_update().get(pk=order_id)
    allowed = {
        Order.Status.CONFIRMED: {Order.Status.SHIPPED},
        Order.Status.SHIPPED: {Order.Status.DELIVERED},
    }
    if order.method == Order.Method.COD and order.status == Order.Status.CONFIRMED:
        allowed[Order.Status.CONFIRMED].add(Order.Status.CANCELLED)
    if next_status not in allowed.get(order.status, set()):
        raise ValidationError(_("This order status change is not allowed."))
    if next_status == Order.Status.CANCELLED:
        _release_stock(order)
    order.status = next_status
    order.save(update_fields=["status", "updated_at"])
    if order.user_id:
        Notification.objects.create(user_id=order.user_id, kind="order_update", resource=order.public_id)
    Audit.objects.create(actor=actor, action=f"order.{order.status}", object_id=order.public_id)


def clean_image(upload, filename="image.jpg"):
    if upload.size > 2_500_000:
        raise ValidationError(_("Images must be smaller than 2.5 MB."))
    try:
        with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 14_000_000:
                raise ValueError
            result = ImageOps.exif_transpose(image).convert("RGB")
            result.thumbnail((1800, 1800))
            temp = BytesIO()
            result.save(temp, format="JPEG", quality=88, optimize=True)
            return ContentFile(temp.getvalue(), name=filename)
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError, ValueError) as exc:
        raise ValidationError(_("Upload a valid JPEG, PNG or WebP image.")) from exc
