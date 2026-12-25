import logging

import stripe
from accounts.models import User
from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin import AdminSite
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import TruncDay
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from . import models as m
from .forms import ReplyForm
from .middleware import throttle
from .payments import initiate_full_refund
from .services import clean_image, transition_order
from .tasks import send_support_reply

logger = logging.getLogger(__name__)


class StaffAuthenticationForm(AdminAuthenticationForm):
    username = forms.EmailField(label=_("Email address"), max_length=254)

    def clean_username(self):
        return self.cleaned_data["username"].lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.email_verified:
            raise ValidationError(_("Verify your email before signing in."))


class NileAdmin(AdminSite):
    site_header = "Nile Market Operations"
    site_title = "Nile Market Operations"
    index_title = _("Store management")
    login_form = StaffAuthenticationForm

    def has_permission(self, request):
        return super().has_permission(request) and (
            not settings.VIDEO_DEMO
            or (request.user.email_verified and request.session.get("walkthrough_staff") == request.user.pk)
        )

    def login(self, request, extra_context=None):
        if settings.VIDEO_DEMO:
            from market.video_demo import staff_login

            return staff_login(request, self, extra_context)
        per_email = throttle(
            "staff_email", 8, 300, identity=lambda req: req.POST.get("username", "").lower()[:254]
        )
        per_ip = throttle("staff_ip", 20, 300)
        return per_ip(per_email(super().login))(request, extra_context)

    def index(self, request, extra_context=None):
        cards, trend, popular = [], [], []
        if request.user.has_perm("market.view_order"):
            delivered = (
                m.Order.objects.filter(status=m.Order.Status.DELIVERED)
                .filter(method=m.Order.Method.COD)
                .union(
                    m.Order.objects.filter(
                        status=m.Order.Status.DELIVERED, payment__status=m.Payment.Status.PAID
                    )
                )
                .order_by()
            )
            revenue_qs = m.Order.objects.filter(pk__in=delivered.values("pk"))
            counts = dict(m.Order.objects.order_by().values_list("status").annotate(n=Count("pk")))
            cards += [
                (_("Orders"), sum(counts.values())),
                (_("Awaiting payment"), counts.get(m.Order.Status.PAYMENT, 0)),
                (_("Delivered"), counts.get(m.Order.Status.DELIVERED, 0)),
                (_("Cancelled"), counts.get(m.Order.Status.CANCELLED, 0)),
                (
                    _("Delivered order value (EGP)"),
                    revenue_qs.aggregate(amount=Sum("total", default=0))["amount"],
                ),
            ]
            trend = list(
                revenue_qs.annotate(day=TruncDay("created_at"))
                .values("day")
                .annotate(total=Sum("total"), volume=Count("pk"))
                .order_by("-day")[:10]
            )[::-1]
            peak = max((row["total"] for row in trend), default=0)
            for row in trend:
                row["percentage"] = int(row["total"] / peak * 100) if peak else 0
            popular = (
                m.OrderLine.objects.filter(order__in=revenue_qs)
                .values("name_en")
                .annotate(units=Sum("quantity"))
                .order_by("-units")[:8]
            )
        if request.user.has_perm("market.view_product"):
            cards += [
                (_("Active products"), m.Product.objects.filter(active=True).count()),
                (_("Low-stock variants"), m.Variant.objects.filter(stock__lt=5, enabled=True).count()),
            ]
        if request.user.has_perm("accounts.view_user"):
            cards.append((_("Customers"), User.objects.filter(is_staff=False, email_verified=True).count()))
        if request.user.has_perm("market.view_ticket"):
            cards.append((_("Open tickets"), m.Ticket.objects.filter(status=m.Ticket.Status.OPEN).count()))
        return super().index(
            request, {**(extra_context or {}), "cards": cards, "trend": trend, "popular": popular}
        )

    def get_urls(self):
        return [
            path("support/<int:pk>/reply/", self.admin_view(self.staff_reply), name="support_reply")
        ] + super().get_urls()

    def staff_reply(self, request, pk):
        from django.contrib.admin.models import ADDITION, LogEntry
        from django.contrib.admin.options import get_content_type_for_model
        from django.core.exceptions import PermissionDenied
        from django.shortcuts import get_object_or_404

        if not request.user.has_perms(["market.view_ticket", "market.add_ticketmessage"]):
            raise PermissionDenied
        ticket = get_object_or_404(m.Ticket.objects.select_related("customer"), pk=pk)
        form = ReplyForm(request.POST or None, request.FILES or None)
        if request.method == "POST" and form.is_valid():
            with transaction.atomic():
                ticket = m.Ticket.objects.select_for_update().get(pk=ticket.pk)
                if ticket.status == m.Ticket.Status.CLOSED:
                    form.add_error(None, _("This conversation is closed."))
                else:
                    msg = form.save(commit=False)
                    msg.ticket, msg.author, msg.from_staff = ticket, request.user, True
                    msg.save()
                    alert = m.Notification.objects.create(
                        user_id=ticket.customer_id, kind="support_reply", resource=ticket.public_id
                    )
                    LogEntry.objects.create(
                        user=request.user,
                        content_type=get_content_type_for_model(m.TicketMessage),
                        object_id=msg.pk,
                        object_repr="Customer support reply",
                        action_flag=ADDITION,
                    )
                    lang = get_language()
                    transaction.on_commit(lambda: enqueue_reply(alert.pk, lang))
                    messages.success(request, _("The reply is available in the customer’s account."))
                    return redirect("admin:market_ticket_change", ticket.pk)
        return render(
            request, "admin/reply.html", {**self.each_context(request), "ticket": ticket, "form": form}
        )


def enqueue_reply(notification, locale):
    try:
        send_support_reply.delay(notification, locale)
    except Exception:
        # In-app notification remained committed. Log only the internal notification id for retry.
        logger.exception("Support email enqueue failed for notification %s", notification)


site = NileAdmin()


class StaffUsers(admin.ModelAdmin):
    list_display = ["email", "email_verified", "is_active", "is_staff", "date_joined"]
    search_fields = ["email", "first_name", "last_name"]
    exclude = ["password"]
    readonly_fields = ["date_joined", "last_login", "email_verified"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_readonly_fields(self, request, obj=None):
        return [*super().get_readonly_fields(request, obj), "email"]


class GroupAdmin(admin.ModelAdmin):
    filter_horizontal = ("permissions",)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class ProtectedHistory(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class StaffMessageAdmin(ProtectedHistory):
    exclude = ["attachment"]
    readonly_fields = ["download"]
    list_display = ["ticket", "from_staff", "created_at"]
    search_fields = ["ticket__subject", "ticket__customer__email"]

    @admin.display(description=_("Attachment"))
    def download(self, obj):
        return (
            format_html('<a href="{}">{}</a>', reverse("attachment", args=["ticket", obj.pk]), _("Download"))
            if obj and obj.attachment
            else "—"
        )


class TicketAdmin(admin.ModelAdmin):
    list_display = ["subject", "customer", "status", "priority", "assigned", "created_at"]
    search_fields = ["subject", "customer__email"]
    list_filter = ["status", "priority"]
    readonly_fields = ["customer", "subject", "history"]
    autocomplete_fields = []

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description=_("Conversation history"))
    def history(self, obj):
        return format_html(
            '<a href="{}?ticket__id__exact={}">{}</a> · <a href="{}">{}</a>',
            reverse("admin:market_ticketmessage_changelist"),
            obj.pk,
            _("Read messages"),
            reverse("admin:support_reply", args=[obj.pk]),
            _("Reply"),
        )


class ReturnAdmin(admin.ModelAdmin):
    list_display = ["public_id", "item", "status", "created_at"]
    list_filter = ["status"]
    exclude = ["attachment"]
    readonly_fields = ["item", "reason", "download"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description=_("Attachment"))
    def download(self, obj):
        return (
            format_html('<a href="{}">{}</a>', reverse("attachment", args=["return", obj.pk]), _("Download"))
            if obj and obj.attachment
            else "—"
        )


class OrderLineInline(admin.TabularInline):
    model = m.OrderLine
    extra = 0
    readonly_fields = ["name_en", "name_ar", "sku", "quantity", "unit_price"]
    fields = readonly_fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class OrderAdmin(admin.ModelAdmin):
    list_display = ["public_id", "status", "method", "total", "created_at"]
    list_filter = ["status", "method", "created_at"]
    search_fields = ["public_id", "email", "tracking"]
    readonly_fields = [field.name for field in m.Order._meta.fields if field.name != "tracking"]
    inlines = [OrderLineInline]
    actions = ["mark_shipped", "mark_delivered", "cancel_cod", "start_refund"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_refund_permission(self, request):
        return request.user.has_perm("market.process_refunds")

    def _transition(self, request, queryset, status):
        for order_id in queryset.values_list("pk", flat=True)[:200]:
            try:
                transition_order(order_id, status, request.user)
            except ValidationError as exc:
                self.message_user(request, exc.messages[0], level=messages.WARNING)

    @admin.action(description=_("Mark selected orders shipped"), permissions=["change"])
    def mark_shipped(self, request, queryset):
        self._transition(request, queryset, m.Order.Status.SHIPPED)

    @admin.action(description=_("Mark selected orders delivered"), permissions=["change"])
    def mark_delivered(self, request, queryset):
        self._transition(request, queryset, m.Order.Status.DELIVERED)

    @admin.action(description=_("Cancel selected cash-on-delivery orders"), permissions=["change"])
    def cancel_cod(self, request, queryset):
        self._transition(request, queryset, m.Order.Status.CANCELLED)

    @admin.action(description=_("Request full card refund for one selected order"), permissions=["refund"])
    def start_refund(self, request, queryset):
        if queryset.count() != 1:
            return self.message_user(request, _("Select exactly one order."), level=messages.ERROR)
        try:
            initiate_full_refund(queryset.first().pk, request.user)
        except (ValidationError, m.Payment.DoesNotExist, stripe.StripeError):
            self.message_user(
                request,
                _("Refund could not be confirmed. Check the original payment and return state."),
                level=messages.ERROR,
            )
        else:
            self.message_user(
                request, _("Refund requested. Check the refund status for provider confirmation.")
            )


class VariantAdmin(admin.ModelAdmin):
    list_display = ["sku", "product", "stock", "enabled"]
    search_fields = ["sku", "product__name_en", "product__name_ar"]
    list_filter = ["enabled"]

    def get_readonly_fields(self, request, obj=None):
        # Prevent stale model-form submissions overwriting a concurrent purchase.
        return ["stock", "product"] if obj else []

    actions = ["inventory_adjust"]

    @admin.action(description=_("Adjust stock for selected variant"), permissions=["change"])
    def inventory_adjust(self, request, queryset):
        from django.db.models import F
        from django.template.response import TemplateResponse

        if queryset.count() != 1:
            return self.message_user(request, _("Select exactly one variant."), level=messages.ERROR)
        variant = queryset.first()
        if request.POST.get("apply_adjustment") == "1":
            field = forms.IntegerField(min_value=-1_000_000, max_value=1_000_000)
            try:
                delta = field.clean(request.POST.get("delta"))
            except ValidationError:
                return self.message_user(
                    request, _("Enter a valid inventory adjustment."), level=messages.ERROR
                )
            with transaction.atomic():
                if m.Variant.objects.filter(pk=variant.pk, stock__gte=max(-delta, 0)).update(
                    stock=F("stock") + delta
                ):
                    m.Audit.objects.create(
                        actor=request.user, action=f"inventory.adjust.{delta}", object_id=variant.pk
                    )
                    self.message_user(request, _("Inventory adjusted."))
                else:
                    self.message_user(request, _("Adjustment would make stock negative."), level=messages.ERROR)
            return None
        return TemplateResponse(
            request,
            "admin/adjust_inventory.html",
            {**site.each_context(request), "variant": variant, "title": _("Adjust inventory")},
        )


class SafeImageForm(forms.ModelForm):
    file = forms.FileField()

    def clean_file(self):
        file = self.cleaned_data["file"]
        return clean_image(file) if isinstance(file, UploadedFile) else file


class ProductImageAdmin(admin.ModelAdmin):
    form = SafeImageForm
    list_display = ["product", "position"]


class ProductAdmin(admin.ModelAdmin):
    list_display = ["name_en", "price", "category", "featured", "active"]
    list_filter = ["category", "active", "featured"]
    search_fields = ["name_en", "name_ar", "variants__sku"]


class ReviewAdmin(admin.ModelAdmin):
    list_display = ["product", "rating", "visible", "created_at"]
    readonly_fields = ["author", "product", "rating", "body", "created_at"]
    list_filter = ["visible", "rating"]

    def has_add_permission(self, request):
        return False


class SettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return super().has_add_permission(request) and not m.StoreSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


model_admin = {
    User: StaffUsers,
    Group: GroupAdmin,
    m.Product: ProductAdmin,
    m.ProductImage: ProductImageAdmin,
    m.Variant: VariantAdmin,
    m.Order: OrderAdmin,
    m.ReturnRequest: ReturnAdmin,
    m.Ticket: TicketAdmin,
    m.TicketMessage: StaffMessageAdmin,
    m.Review: ReviewAdmin,
    m.StoreSettings: SettingsAdmin,
}
for model, admin_class in model_admin.items():
    site.register(model, admin_class)
for model in [m.Payment, m.PaymentEvent, m.Refund, m.Audit, m.Notification, m.AIMessage]:
    site.register(model, ProtectedHistory)
for model in [m.Department, m.Category, m.Brand, m.Delivery, m.Coupon, m.Page, m.Banner]:
    site.register(model)
