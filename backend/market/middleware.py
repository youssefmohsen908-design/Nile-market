from functools import wraps
from hashlib import sha256

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse


def throttle(scope, max_hits, seconds=60, identity=None):
    def decorate(func):
        @wraps(func)
        def view(request, *args, **kwargs):
            if request.method == "POST":
                ip = request.META.get("HTTP_X_REAL_IP" if settings.PRODUCTION else "REMOTE_ADDR", "unknown")
                partition = identity(request) if identity else ip
                key = f"quota:{scope}:" + sha256(str(partition).encode()).hexdigest()
                if not cache.add(key, 1, seconds):
                    try:
                        hits = cache.incr(key)
                    except ValueError:
                        cache.add(key, 1, seconds)
                        hits = 1
                    if hits > max_hits:
                        return HttpResponse(status=429, headers={"Retry-After": str(seconds)})
            return func(request, *args, **kwargs)

        return view

    return decorate


class SecurityHeaders:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # Django Admin uses computed inline styles. No inline scripts are enabled.
        style = "'self' 'unsafe-inline'" if request.path.startswith("/admin/") else "'self'"
        response.setdefault(
            "Content-Security-Policy",
            f"default-src 'none'; script-src 'self'; style-src {style}; "
            "img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; object-src 'none'",
        )
        matched = request.resolver_match
        if matched and matched.url_name in {"api_orders", "api_order", "api_cart", "api_assistant"}:
            response["Cache-Control"] = "private, no-store"
        if (
            not settings.PRODUCTION
            or not settings.INDEXABLE
            or not matched
            or matched.url_name
            not in {"home", "department", "product", "listing", "policy", "robots", "sitemap"}
            or request.GET
        ):
            response.setdefault("X-Robots-Tag", "noindex, nofollow")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response


class WalkthroughLoopback:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.core.exceptions import DisallowedHost
        from django.http import HttpResponseNotFound

        try:
            allowed = (
                request.META.get("REMOTE_ADDR") == "127.0.0.1"
                and request.get_host() == settings.WALKTHROUGH_BIND
                and not any(k.startswith(("HTTP_X_FORWARDED_", "HTTP_FORWARDED")) for k in request.META)
            )
        except DisallowedHost:
            allowed = False
        if not allowed:
            return HttpResponseNotFound()
        return self.get_response(request)
