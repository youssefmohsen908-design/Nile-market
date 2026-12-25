import uuid
from datetime import timedelta
from decimal import Decimal

import stripe
from accounts.views import verified_only
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import IntegrityError, connections, transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .forms import CheckoutForm, ReplyForm, ReturnForm, ReviewForm, TicketForm
from .language import remember_language
from .middleware import throttle
from .models import (
    Banner,
    Brand,
    Category,
    Department,
    Newsletter,
    Order,
    OrderLine,
    Page,
    Payment,
    Product,
    ReturnRequest,
    Review,
    StoreSettings,
    Ticket,
    TicketMessage,
    Wishlist,
)
from .payments import hosted_session, process_event, verified_event
from .services import cart_values, catalog, change_cart, create_order, snapshot, totals


def home(request):
    departments = (
        Department.objects.filter(show_in_nav=True)
        .annotate(products_count=Count("categories__products", filter=Q(categories__products__active=True)))
        .order_by("position", "pk")
    )
    return render(
        request,
        "home.html",
        {
            "banner": Banner.objects.filter(active=True).first(),
            "tiles": departments,
            "featured": catalog({}).filter(featured=True)[:8],
            "arrivals": catalog({"sort": "new"})[:4],
            "offers": catalog({"sale": "1"})[:4],
        },
    )


def listing(request, department=None):
    params = request.GET.copy()
    section = get_object_or_404(Department, slug=department) if department else None
    if section:
        params["department"] = section.slug
    categories = Category.objects.select_related("department").order_by("department__position", "pk")
    if section:
        categories = categories.filter(department=section)
    errors = []
    try:
        products = catalog(params)
    except ValidationError as exc:
        errors = exc.messages
        products = Product.objects.none()
    page = Paginator(products, 20).get_page(params.get("page"))
    query = params.copy()
    query.pop("page", None)
    return render(
        request,
        "listing.html",
        {
            "page": page,
            "section": section,
            "categories": categories,
            "brands": Brand.objects.all(),
            "params": params,
            "selected_categories": params.getlist("category"),
            "query": query.urlencode(),
            "errors": errors,
        },
        status=400 if errors else 200,
    )


def product_detail(request, slug):
    product = get_object_or_404(catalog({}), slug=slug)
    can_review = bool(
        request.user.is_authenticated
        and request.user.email_verified
        and OrderLine.objects.filter(
            order__user=request.user, order__status=Order.Status.DELIVERED, variant__product=product
        ).exists()
    )
    return render(
        request,
        "product.html",
        {
            "product": product,
            "can_review": can_review,
            "reviews": product.reviews.filter(visible=True).order_by("-created_at")[:20],
            "related": catalog({"category": product.category.slug}).exclude(pk=product.pk)[:4],
            "review_form": ReviewForm(),
            "canonical": settings.SITE_URL + request.path,
        },
    )


@verified_only
@require_POST
@throttle("review", 15, 3600)
def review_submit(request, slug):
    product = get_object_or_404(Product, slug=slug, active=True)
    if not OrderLine.objects.filter(
        order__user=request.user, order__status=Order.Status.DELIVERED, variant__product=product
    ).exists():
        raise Http404
    form = ReviewForm(request.POST)
    if form.is_valid():
        Review.objects.update_or_create(
            author=request.user, product=product, defaults={**form.cleaned_data, "visible": False}
        )
        messages.success(request, _("Your review was submitted for moderation."))
    else:
        messages.error(request, _("Enter a rating from one to five and a valid review."))
    return redirect("product", slug=slug)


@never_cache
def cart(request):
    rows = cart_context(request)
    return render(request, "cart.html", rows)


def cart_context(request):
    rows = [
        {"variant": v, "quantity": qty, "total": v.product.price * qty}
        for v, qty in snapshot(cart_values(request))
    ]
    return {"rows": rows, "subtotal": sum((row["total"] for row in rows), start=Decimal(0))}


@require_POST
@throttle("cart", 120)
def cart_change(request):
    try:
        raw_id, raw_qty = request.POST.get("variant", ""), request.POST.get("quantity", "")
        if len(raw_id) > 18 or len(raw_qty) > 2:
            raise ValueError
        variant_id, quantity = int(raw_id), int(raw_qty)
        change_cart(request, variant_id, quantity, append=request.POST.get("mode") == "add")
    except (ValidationError, ValueError) as exc:
        messages.error(
            request, exc.messages[0] if isinstance(exc, ValidationError) else _("Invalid cart item.")
        )
    else:
        if request.POST.get("next") == "checkout":
            return redirect("checkout")
        messages.success(request, _("Cart updated."))
    return redirect("cart")


@never_cache
@throttle("checkout", 40)
def checkout(request):
    rows = cart_context(request)
    if settings.VIDEO_DEMO:
        from market.video_demo import preview

        return preview(request, rows)
    stripe_enabled = settings.STRIPE_MODE == "live" or (
        settings.STRIPE_MODE == "test" and not settings.PRODUCTION
    )
    store = StoreSettings.objects.filter(pk=1).first()
    choices = ([Order.Method.COD] if store and store.cod_enabled else []) + (
        [Order.Method.STRIPE] if stripe_enabled else []
    )
    quote = None
    stage = request.POST.get("stage")
    if request.method == "GET":
        key = str(uuid.uuid4())
        request.session["checkout_keys"] = [*request.session.get("checkout_keys", [])[-14:], key]
        initial = {"key": key}
        if request.user.is_authenticated:
            initial.update(email=request.user.email, customer_name=request.user.get_full_name())
            raw_address = request.GET.get("address", "")
            if (
                len(raw_address) < 18
                and raw_address.isascii()
                and raw_address.isdigit()
                and (addr := request.user.addresses.filter(pk=int(raw_address)).first())
            ):
                initial.update(
                    customer_name=addr.recipient,
                    address=addr.street,
                    phone=addr.phone,
                    city=addr.city,
                    region=addr.region,
                )
        form = CheckoutForm(initial=initial, choices=choices)
    elif stage == "switch-details":
        # Carry the unsent form through the browser POST; do not order or store the draft.
        form = CheckoutForm(initial=request.POST.dict(), choices=choices)
    else:
        form = CheckoutForm(request.POST, choices=choices)
        if form.is_valid() and store:
            try:
                if stage == "confirm":
                    order, _created = create_order(request, form.cleaned_data, stripe_enabled=stripe_enabled)
                    return redirect("order_detail", order_id=order.public_id)
                data = form.cleaned_data
                items = snapshot(cart_values(request))
                if not items:
                    raise ValidationError(_("Your cart is empty."))
                quote = totals(items, data["delivery"], data["coupon"], store)
                form = CheckoutForm(initial={**data, "accepted_total": quote["total"]}, choices=choices)
            except ValidationError as exc:
                form.add_error(None, exc)
    response = render(
        request,
        "checkout.html",
        {
            **rows,
            "form": form,
            "quote": quote,
            "has_methods": bool(choices),
            "switch_checkout_form": bool(choices and rows["rows"]),
            "saved_addresses": request.user.addresses.all() if request.user.is_authenticated else (),
        },
    )

    return (
        remember_language(response, request.LANGUAGE_CODE)
        if stage in {"switch-details", "switch-review"}
        else response
    )


def owned_order(request, order_id):
    orders = Order.objects.prefetch_related("lines", "lines__return_request").select_related(
        "payment", "refund"
    )
    owner = Q(user__isnull=True, idempotency_key__in=request.session.get("guest_keys", []))
    if request.user.is_authenticated:
        owner |= Q(user=request.user)
    return get_object_or_404(orders.filter(owner), public_id=order_id)


@never_cache
def order_detail(request, order_id):
    order = owned_order(request, order_id)
    return render(request, "order.html", {"order": order})


@verified_only
@never_cache
def orders(request):
    page = Paginator(Order.objects.filter(user=request.user).select_related("payment", "refund"), 20).get_page(
        request.GET.get("page")
    )
    return render(request, "orders.html", {"page": page})


@require_POST
@never_cache
@throttle("pay", 10, 60)
def pay(request, order_id):
    order = owned_order(request, order_id)
    payment = get_object_or_404(Payment, order=order, status=Payment.Status.NEW)
    try:
        return redirect(hosted_session(payment))
    except (stripe.StripeError, ValidationError):
        messages.error(request, _("Card checkout is temporarily unavailable. No payment has been confirmed."))
        return redirect("order_detail", order_id=order_id)


@csrf_exempt
@require_POST
def stripe_webhook(request):
    if len(request.body) > 256_000:
        return HttpResponse(status=413)
    try:
        event = verified_event(request.body, request.headers.get("Stripe-Signature", ""))
        process_event(event)
    except (stripe.SignatureVerificationError, ValueError, ValidationError, KeyError):
        return HttpResponse(status=400)
    return HttpResponse(status=204)


@verified_only
@never_cache
def wishlist(request):
    page = Paginator(catalog({}).filter(wishlist__user=request.user), 20).get_page(request.GET.get("page"))
    return render(request, "wishlist.html", {"page": page})


@verified_only
@require_POST
@throttle("wishlist", 60)
def wishlist_change(request, slug):
    product = get_object_or_404(Product, slug=slug, active=True)
    if request.POST.get("remove") == "1":
        Wishlist.objects.filter(user=request.user, product=product).delete()
    else:
        Wishlist.objects.get_or_create(user=request.user, product=product)
        messages.success(request, _("Saved to your wishlist."))
    return redirect("wishlist")


@never_cache
def policy(request, slug):
    return render(request, "policy.html", {"page_content": get_object_or_404(Page, slug=slug, published=True)})


def help_center(request):
    return render(request, "help.html")


@verified_only
@never_cache
@throttle("support_create", 8, 600)
def tickets(request):
    form = TicketForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            ticket = form.save(commit=False)
            ticket.customer = request.user
            ticket.save()
            TicketMessage.objects.create(
                ticket=ticket,
                author=request.user,
                body=form.cleaned_data["body"],
                attachment=form.cleaned_data.get("attachment") or "",
            )
        return redirect("ticket", ticket_id=ticket.public_id)
    page = Paginator(Ticket.objects.filter(customer=request.user).order_by("-created_at"), 20).get_page(
        request.GET.get("page")
    )
    return render(request, "tickets.html", {"form": form, "page": page})


@verified_only
@never_cache
@throttle("support_reply", 20, 600)
def ticket_detail(request, ticket_id):
    ticket = get_object_or_404(Ticket, public_id=ticket_id, customer=request.user)
    form = ReplyForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            ticket = Ticket.objects.select_for_update().get(pk=ticket.pk)
            if ticket.status in {Ticket.Status.CLOSED, Ticket.Status.RESOLVED}:
                form.add_error(
                    None, _("This conversation is closed. Open a new ticket if you still need help.")
                )
            else:
                reply = form.save(commit=False)
                reply.author, reply.ticket = request.user, ticket
                reply.save()
                if ticket.status == Ticket.Status.WAITING:
                    ticket.status = Ticket.Status.PROGRESS
                    ticket.save(update_fields=["status"])
                return redirect("ticket", ticket_id=ticket.public_id)
    page = Paginator(ticket.messages.order_by("-created_at"), 25).get_page(request.GET.get("page"))
    return render(request, "ticket.html", {"ticket": ticket, "form": form, "page": page})


@verified_only
@never_cache
@throttle("returns", 10, 600)
def return_create(request, order_id, pk):
    order = get_object_or_404(Order, public_id=order_id, user=request.user, status=Order.Status.DELIVERED)
    item = get_object_or_404(OrderLine, pk=pk, order=order)
    if existing := ReturnRequest.objects.filter(item=item).first():
        return redirect("return_detail", return_id=existing.public_id)
    store = StoreSettings.objects.filter(pk=1).first()
    if (
        not store
        or not store.return_days
        or order.updated_at < timezone.now() - timedelta(days=store.return_days)
    ):
        return render(
            request, "form.html", {"heading": _("Online returns are not available for this order.")}, status=409
        )
    form = ReturnForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                result = form.save(commit=False)
                result.item = item
                result.save()
        except IntegrityError:
            result = get_object_or_404(ReturnRequest, item=item)
        return redirect("return_detail", return_id=result.public_id)
    return render(
        request,
        "form.html",
        {"heading": _("Request a return"), "form": form, "submit": _("Submit request"), "upload": True},
    )


@verified_only
@never_cache
def return_detail(request, return_id):
    result = get_object_or_404(ReturnRequest, public_id=return_id, item__order__user=request.user)
    return render(request, "return_detail.html", {"return_request": result})


@verified_only
@never_cache
@require_GET
def private_attachment(request, kind, pk):
    if kind == "ticket":
        obj = get_object_or_404(TicketMessage.objects.select_related("ticket"), pk=pk)
        if obj.ticket.customer_id != request.user.pk and not request.user.has_perm("market.view_ticketmessage"):
            raise Http404
    elif kind == "return":
        obj = get_object_or_404(ReturnRequest.objects.select_related("item__order"), pk=pk)
        if obj.item.order.user_id != request.user.pk and not request.user.has_perm("market.view_returnrequest"):
            raise Http404
    else:
        raise Http404
    if not obj.attachment:
        raise Http404
    try:
        return FileResponse(
            obj.attachment.open("rb"), as_attachment=True, filename="attachment.jpg", content_type="image/jpeg"
        )
    except FileNotFoundError as exc:
        raise Http404 from exc


@require_GET
def product_image(request, pk):
    from .models import ProductImage

    image = get_object_or_404(ProductImage, pk=pk, product__active=True)
    try:
        return FileResponse(image.file.open("rb"), content_type="image/jpeg")
    except FileNotFoundError as exc:
        raise Http404 from exc


@require_POST
@throttle("newsletter", 6, 600)
def newsletter(request):
    from django import forms

    try:
        email = forms.EmailField(max_length=254).clean(request.POST.get("email", "")).lower()
    except ValidationError:
        messages.error(request, _("Enter a valid email address."))
        return redirect("home")
    if settings.MAIL_READY:
        item, _created = Newsletter.objects.get_or_create(email=email)
        if not item.active:
            url = settings.SITE_URL + reverse("newsletter_confirm", kwargs={"token": item.token})
            try:
                send_mail(
                    _("Confirm your Nile Market newsletter subscription"),
                    url,
                    settings.DEFAULT_FROM_EMAIL,
                    [email],
                )
            except OSError:
                pass
    messages.info(request, _("If a subscription can be started, check your inbox for the confirmation link."))
    return redirect("home")


@never_cache
def newsletter_manage(request, token, subscribe=False):
    record = get_object_or_404(Newsletter, token=token)
    if request.method == "POST":
        record.active = subscribe
        record.token = uuid.uuid4()
        record.save(update_fields=["active", "token"])
        if subscribe:
            url = settings.SITE_URL + reverse("newsletter_unsubscribe", kwargs={"token": record.token})
            try:
                send_mail(
                    _("Your Nile Market newsletter subscription"),
                    _("Unsubscribe: %(url)s") % {"url": url},
                    settings.DEFAULT_FROM_EMAIL,
                    [record.email],
                )
            except OSError:
                pass
        messages.success(request, _("Newsletter preference saved."))
        return redirect("home")
    return render(
        request,
        "form.html",
        {
            "heading": _("Confirm subscription") if subscribe else _("Unsubscribe"),
            "action_only": True,
            "submit": _("Confirm"),
        },
    )


@require_GET
def health(request):
    from django.db import OperationalError

    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
    except OperationalError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
