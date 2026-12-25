from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from django.conf import settings
from django.http import HttpResponseRedirect
from django.urls import Resolver404, resolve, reverse, translate_url
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import override
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST


def local_path(value):
    return (
        value.startswith("/")
        and not value.startswith("//")
        and url_has_allowed_host_and_scheme(value, allowed_hosts=set())
    )


def customer_url(path, language):
    """Translate the current route and its login continuation, not the user's input."""
    target = translate_url(path, language)
    parts = urlsplit(target)
    if not parts.path.endswith("/account/login/"):
        return target
    params = parse_qsl(parts.query, keep_blank_values=True)
    if not any(key == "next" and local_path(value) for key, value in params):
        return target
    params = [
        (key, translate_url(value, language) if key == "next" and local_path(value) else value)
        for key, value in params
    ]
    return urlunsplit(parts._replace(query=urlencode(params)))


def remember_language(response, language):
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME,
        language,
        max_age=settings.LANGUAGE_COOKIE_AGE,
        path=settings.LANGUAGE_COOKIE_PATH,
        domain=settings.LANGUAGE_COOKIE_DOMAIN,
        secure=settings.LANGUAGE_COOKIE_SECURE,
        httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
        samesite=settings.LANGUAGE_COOKIE_SAMESITE,
    )
    return response


@never_cache
@require_POST
def switch_language(request):
    language = request.POST.get("language")
    if language not in {"ar", "en"}:
        language = request.LANGUAGE_CODE
    target = request.POST.get("next", "")
    # Only a resolved storefront page in the selected locale is a valid return target.
    with override(language):
        fallback = reverse("home")
        if not local_path(target) or not urlsplit(target).path.startswith(fallback):
            target = fallback
        else:
            try:
                resolve(urlsplit(target).path)
            except Resolver404:
                target = fallback
    return remember_language(HttpResponseRedirect(target), language)
