"""Offline, opt-in walkthrough handlers. They are not a production MFA provider."""

import secrets
import uuid
from datetime import timedelta

from accounts.models import User, WalkthroughStaffChallenge
from accounts.views import CodeForm
from django.conf import settings
from django.contrib.auth import login
from django.core.mail import send_mail
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .middleware import throttle
from .services import WALKTHROUGH_PHONE


def digest(user, nonce, code):
    return salted_hmac(
        "nile.walkthrough.staff", f"{user.pk}:{user.get_session_auth_hash()}:{nonce}:{code}", algorithm="sha256"
    ).hexdigest()


def allowed():
    if not settings.VIDEO_DEMO:
        raise Http404


@never_cache
@require_http_methods(["GET", "POST"])
@throttle("walkthrough_staff", 10, 120)
def staff_login(request, site, extra_context=None):
    allowed()
    if request.method == "GET" and site.has_permission(request):
        return redirect("admin:index")
    form = site.login_form(request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        staff = form.get_user()
        code = f"{secrets.randbelow(1_000_000):06d}"
        nonce = uuid.uuid4()
        with transaction.atomic():
            WalkthroughStaffChallenge.objects.update_or_create(
                user=staff,
                defaults={
                    "nonce": nonce,
                    "digest": digest(staff, nonce, code),
                    "expires_at": timezone.now() + timedelta(minutes=3),
                    "attempts": 0,
                },
            )
            send_mail(
                "Nile Market demo staff code",
                f"Your verification code: {code}",
                settings.DEFAULT_FROM_EMAIL,
                [staff.email],
            )
        request.session.cycle_key()
        request.session["walkthrough_challenge"] = str(nonce)
        return redirect("video_verify_staff")
    return render(
        request,
        "video_staff.html",
        {**site.each_context(request), **(extra_context or {}), "form": form, "title": "Admin sign in"},
    )


@never_cache
@require_http_methods(["GET", "POST"])
@throttle("walkthrough_staff_code", 16, 120)
def staff_verify(request):
    from .admin import site

    allowed()
    nonce = request.session.get("walkthrough_challenge")
    if not nonce:
        return redirect("admin:login")
    valid = {"nonce": nonce, "expires_at__gt": timezone.now(), "attempts__lt": 5}
    form = CodeForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            challenge = WalkthroughStaffChallenge.objects.select_for_update().filter(**valid).first()
            if not challenge:
                request.session.pop("walkthrough_challenge", None)
                return redirect("admin:login")
            staff = User.objects.filter(
                pk=challenge.user_id, is_active=True, is_staff=True, email_verified=True
            ).first()
            if staff and constant_time_compare(
                challenge.digest, digest(staff, nonce, form.cleaned_data["code"])
            ):
                challenge.delete()
            else:
                challenge.attempts += 1
                challenge.save(update_fields=["attempts"])
                staff = None
        if staff:
            request.session.pop("walkthrough_challenge", None)
            login(request, staff, backend="django.contrib.auth.backends.ModelBackend")
            request.session["walkthrough_staff"] = staff.pk
            return redirect("admin:index")
        form.add_error("code", "Invalid code. Try again.")
    elif not WalkthroughStaffChallenge.objects.filter(**valid).exists():
        request.session.pop("walkthrough_challenge", None)
        return redirect("admin:login")
    return render(
        request,
        "video_staff.html",
        {**site.each_context(request), "form": form, "verify": True, "title": "Verify admin sign in"},
    )


@never_cache
@require_GET
def preview(request, cart):
    allowed()
    items = cart["rows"]
    if len(items) != 1 or items[0]["variant"].product.slug != WALKTHROUGH_PHONE:
        return render(
            request,
            "form.html",
            {
                "heading": "Add one demo phone color to open the payment preview.",
                "form": None,
                "submit": None,
            },
            status=400,
        )
    if not request.user.is_authenticated:
        return redirect("register")
    if not request.user.email_verified:
        return redirect("verify")
    return render(request, "video_payment.html", {"item": items[0], "subtotal": cart["subtotal"]})
