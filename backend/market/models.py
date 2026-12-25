import uuid
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

MONEY = {"max_digits": 12, "decimal_places": 2}


class Bilingual(models.Model):
    name_en = models.CharField(max_length=160)
    name_ar = models.CharField(max_length=160)

    class Meta:
        abstract = True

    @property
    def name(self) -> str:
        return self.name_ar if get_language() == "ar" else self.name_en

    def __str__(self):
        return self.name_en


class Department(Bilingual):
    slug = models.SlugField(unique=True)
    position = models.PositiveSmallIntegerField(default=0)
    show_in_nav = models.BooleanField(default=True)

    class Meta:
        ordering = ["position", "pk"]


class Category(Bilingual):
    slug = models.SlugField(unique=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="categories")

    class Meta:
        verbose_name_plural = "categories"


class Brand(Bilingual):
    slug = models.SlugField(unique=True)


def product_image_path(instance, filename):
    return f"catalog/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Product(Bilingual):
    slug = models.SlugField(unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, null=True, blank=True)
    description_en = models.TextField(blank=True)
    description_ar = models.TextField(blank=True)
    specifications_en = models.TextField(blank=True)
    specifications_ar = models.TextField(blank=True)
    reference_image = models.CharField(blank=True, max_length=80, editable=False)
    price = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal("0.01"))])
    previous_price = models.DecimalField(**MONEY, null=True, blank=True)
    currency = models.CharField(max_length=3, default="EGP", choices=[("EGP", "EGP"), ("USD", "USD")])
    active = models.BooleanField(default=True)
    featured = models.BooleanField(default=False)
    reference = models.BooleanField(default=False, editable=False)
    position = models.PositiveSmallIntegerField(default=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="product_price_positive"),
            models.CheckConstraint(
                condition=Q(previous_price__isnull=True) | Q(previous_price__gt=F("price")),
                name="product_discount_valid",
            ),
            models.CheckConstraint(
                condition=Q(currency="EGP") | Q(currency="USD", reference=True, slug="iphone-18-pro-max-demo"),
                name="product_currency_supported",
            ),
        ]
        indexes = [models.Index(fields=["active", "category", "price"])]

    def localized(self, field):
        return getattr(self, f"{field}_ar" if get_language() == "ar" else f"{field}_en")

    @property
    def description(self) -> str:
        return self.localized("description")

    @property
    def specifications(self):
        return self.localized("specifications")

    @property
    def discount(self):
        return int((self.previous_price - self.price) / self.previous_price * 100) if self.previous_price else 0


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    file = models.ImageField(upload_to=product_image_path)
    alt_en = models.CharField(max_length=140, blank=True)
    alt_ar = models.CharField(max_length=140, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]


class Variant(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="variants")
    sku = models.CharField(max_length=40, unique=True)
    name_en = models.CharField(max_length=90, blank=True)
    name_ar = models.CharField(max_length=90, blank=True)
    stock = models.PositiveIntegerField(default=0)
    enabled = models.BooleanField(default=True)

    @property
    def label(self):
        return (self.name_ar if get_language() == "ar" else self.name_en) or self.sku

    def __str__(self):
        return self.sku


class Wishlist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="unique_wishlist_item")]


class Cart(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)


class CartLine(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey(Variant, on_delete=models.CASCADE)
    quantity = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "variant"], name="unique_cart_item"),
            models.CheckConstraint(condition=Q(quantity__range=(1, 99)), name="cart_quantity_range"),
        ]


class Delivery(Bilingual):
    slug = models.SlugField(unique=True)
    fee = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal(0))])
    enabled = models.BooleanField(default=False)
    regions = models.CharField(
        max_length=500, blank=True, help_text="Comma-separated exact regions. Blank means nationwide."
    )

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(fee__gte=0), name="delivery_fee_nonnegative")]


class Coupon(models.Model):
    code = models.SlugField(unique=True)
    percent = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(90)])
    enabled = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(percent__range=(1, 90)), name="coupon_percent_valid")]

    def save(self, *args, **kwargs):
        self.code = self.code.upper()
        super().save(*args, **kwargs)


class Order(models.Model):
    class Status(models.TextChoices):
        PAYMENT = "payment", _("Awaiting payment")
        CONFIRMED = "confirmed", _("Confirmed")
        SHIPPED = "shipped", _("Shipped")
        DELIVERED = "delivered", _("Delivered")
        CANCELLED = "cancelled", _("Cancelled")

    class Method(models.TextChoices):
        COD = "cod", _("Cash on delivery")
        STRIPE = "stripe", _("Secure card checkout")

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    idempotency_key = models.UUIDField(unique=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name="orders"
    )
    status = models.CharField(max_length=16, choices=Status, default=Status.CONFIRMED, db_index=True)
    method = models.CharField(max_length=10, choices=Method)
    customer_name = models.CharField(max_length=140)
    email = models.EmailField()
    phone = models.CharField(max_length=35)
    address = models.CharField(max_length=250)
    city = models.CharField(max_length=90)
    region = models.CharField(max_length=90)
    delivery_name = models.CharField(max_length=160)
    coupon_code = models.CharField(max_length=50, blank=True)
    currency = models.CharField(max_length=3, default="EGP")
    subtotal = models.DecimalField(**MONEY)
    discount = models.DecimalField(**MONEY, default=0)
    tax = models.DecimalField(**MONEY, default=0)
    shipping = models.DecimalField(**MONEY)
    total = models.DecimalField(**MONEY)
    tracking = models.CharField(max_length=90, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal__gt=0, total__gte=0, discount__gte=0, tax__gte=0, shipping__gte=0),
                name="order_amounts_valid",
            ),
            models.CheckConstraint(
                condition=Q(total=F("subtotal") - F("discount") + F("tax") + F("shipping")),
                name="order_total_consistent",
            ),
        ]

    def __str__(self):
        return str(self.public_id)


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="lines")
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT)
    name_en = models.CharField(max_length=160)
    name_ar = models.CharField(max_length=160)
    sku = models.CharField(max_length=40)
    unit_price = models.DecimalField(**MONEY)
    quantity = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__range=(1, 99), unit_price__gt=0), name="order_line_valid"
            )
        ]


class Payment(models.Model):
    class Status(models.TextChoices):
        NEW = "new", _("Awaiting payment")
        PAID = "paid", _("Paid")
        EXPIRED = "expired", _("Expired")
        FAILED = "failed", _("Failed")
        REFUNDED = "refunded", _("Refunded")

    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="payment")
    status = models.CharField(max_length=12, choices=Status, default=Status.NEW)
    session_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    intent_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    checkout_url = models.URLField(max_length=2048, blank=True)
    stripe_test = models.BooleanField(default=True)
    initializing_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class PaymentEvent(models.Model):
    event_id = models.CharField(max_length=255, unique=True)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT)
    kind = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)


class Review(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    body = models.TextField(max_length=1200)
    visible = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["author", "product"], name="one_review_per_customer"),
            models.CheckConstraint(condition=Q(rating__range=(1, 5)), name="review_rating_valid"),
        ]


class Ticket(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        PROGRESS = "progress", _("In progress")
        WAITING = "waiting", _("Waiting for customer")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed")

    class Priority(models.TextChoices):
        LOW = "low", _("Low")
        NORMAL = "normal", _("Normal")
        HIGH = "high", _("High")
        URGENT = "urgent", _("Urgent")

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tickets")
    assigned = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        limit_choices_to={"is_staff": True},
        related_name="assigned_tickets",
    )
    subject = models.CharField(max_length=160)
    status = models.CharField(max_length=12, choices=Status, default=Status.OPEN, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority, default=Priority.NORMAL)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.subject


def private_file_path(instance, filename):
    return f"private/{uuid.uuid4().hex}.jpg"


class TicketMessage(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="messages")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    from_staff = models.BooleanField(default=False)
    body = models.TextField(max_length=3000)
    attachment = models.FileField(upload_to=private_file_path, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ReturnRequest(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        INFO = "info", _("More information needed")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")
        RECEIVED = "received", _("Received")

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    item = models.OneToOneField(OrderLine, on_delete=models.PROTECT, related_name="return_request")
    reason = models.TextField(max_length=1700)
    attachment = models.FileField(upload_to=private_file_path, blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.OPEN, db_index=True)
    note = models.TextField(max_length=1500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Refund(models.Model):
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="refund")
    provider_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    amount = models.DecimalField(**MONEY)
    state = models.CharField(max_length=20, default="pending")

    class Meta:
        permissions = [("process_refunds", "Can request full card refunds")]

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=30)
    resource = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)


class AIMessage(models.Model):
    # Retain minimal operational history, not customer prompts or private responses.
    conversation = models.UUIDField(db_index=True)
    language = models.CharField(max_length=2)
    intent = models.CharField(max_length=30)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name_plural = "AI messages"


class Audit(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=50)
    object_id = models.CharField(max_length=90)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)


class Newsletter(models.Model):
    email = models.EmailField(unique=True)
    active = models.BooleanField(default=False)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)


class StoreSettings(models.Model):
    singleton = models.PositiveSmallIntegerField(default=1, primary_key=True, editable=False)
    cod_enabled = models.BooleanField(default=False)
    return_days = models.PositiveSmallIntegerField(default=0, help_text="Zero disables online return requests.")
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(Decimal(0)), MaxValueValidator(Decimal(100))],
    )
    prices_include_tax = models.BooleanField(default=True)
    announcement_en = models.CharField(max_length=180, blank=True)
    announcement_ar = models.CharField(max_length=180, blank=True)
    contact_email = models.EmailField(blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(singleton=1, tax_rate__range=(0, 100)), name="store_settings_singleton"
            )
        ]


class Page(Bilingual):
    slug = models.SlugField(unique=True)
    text_en = models.TextField()
    text_ar = models.TextField()
    published = models.BooleanField(default=False)
    navigation = models.BooleanField(default=False)

    @property
    def text(self):
        return self.text_ar if get_language() == "ar" else self.text_en


class Banner(Bilingual):
    body_en = models.CharField(max_length=250)
    body_ar = models.CharField(max_length=250)
    active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ["position", "pk"]

    @property
    def body(self):
        return self.body_ar if get_language() == "ar" else self.body_en
