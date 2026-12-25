from django import template
from django.templatetags.static import static
from django.urls import reverse

from ..formatting import format_money, format_usd

register = template.Library()
register.filter("money", format_money)


@register.simple_tag
def photo(product):
    if product.reference_image:
        return static(product.reference_image)
    images = list(product.images.all())
    return reverse("image", args=[images[0].pk]) if images else static("market/img/placeholder.svg")


@register.simple_tag
def sale_variant(product):
    return next((v for v in product.variants.all() if v.enabled and v.stock > 0), None)


@register.inclusion_tag("partials/icon.html")
def icon(name, size=20):
    return {"name": name, "size": size}


@register.filter
def usd(value):
    return format_usd(value)


@register.filter
def demo_color(variant):
    color = variant.sku.lower().removeprefix("demo-phone-")
    return color if color in {"silver", "midnight", "burgundy"} else "silver"


@register.simple_tag
def variant_photo(variant):
    if variant.product.currency == "USD":
        return static(f"market/img/demo/phone-{demo_color(variant)}.svg")
    return photo(variant.product)
