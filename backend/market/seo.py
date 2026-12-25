from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.http import Http404, HttpResponse
from django.urls import reverse, translate_url
from django.views.decorators.vary import vary_on_cookie

from .language import customer_url
from .models import Department, Product


def indexable():
    return settings.PRODUCTION and settings.INDEXABLE


def metadata(request):
    match = request.resolver_match
    public = bool(match and match.url_name in {"home", "department", "product", "listing", "policy"})
    path = request.path
    return {
        "indexable": indexable() and public and not request.GET,
        "canonical_url": settings.SITE_URL + path,
        "alternate_ar": settings.SITE_URL + translate_url(path, "ar"),
        "alternate_en": settings.SITE_URL + translate_url(path, "en"),
        "url_ar": customer_url(request.get_full_path(), "ar"),
        "url_en": customer_url(request.get_full_path(), "en"),
    }


def robots(request):
    if not indexable():
        return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")
    excluded = ["admin/", "api/", "healthz/", "private/", "payments/"]
    for lang in ["ar", "en"]:
        excluded.extend(
            f"{lang}/{path}/"
            for path in ["account", "cart", "checkout", "orders", "support", "returns", "newsletter"]
        )
    return HttpResponse(
        "User-agent: *\n"
        + "".join(f"Disallow: /{rule}\n" for rule in excluded)
        + f"Sitemap: {settings.SITE_URL}/sitemap.xml\n",
        content_type="text/plain",
    )


class ProductSitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    protocol = "https"

    def items(self):
        return Product.objects.filter(active=True, reference=False).order_by("pk").only("slug")

    def location(self, item):
        return reverse("product", args=[item.slug])


class DepartmentSitemap(ProductSitemap):
    def items(self):
        return (
            Department.objects.filter(
                show_in_nav=True, categories__products__active=True, categories__products__reference=False
            )
            .distinct()
            .order_by("pk")
            .only("slug")
        )

    def location(self, item):
        return reverse("department", args=[item.slug])


class HomeSitemap(ProductSitemap):
    def items(self):
        return ["home", "listing"]

    def location(self, item):
        return reverse(item)


def sitemap(request):
    from django.contrib.sitemaps.views import sitemap as django_sitemap

    if not indexable():
        raise Http404
    return django_sitemap(
        request, {"pages": HomeSitemap, "products": ProductSitemap, "departments": DepartmentSitemap}
    )


@vary_on_cookie
def localized_root(request):
    from django.shortcuts import redirect
    from django.utils.translation import override

    language = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, settings.LANGUAGE_CODE)
    with override(language if language in {"ar", "en"} else settings.LANGUAGE_CODE):
        return redirect("home")
