import secrets
from datetime import timedelta
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import AuthenticationForm
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from market.middleware import throttle
from market.services import merge_cart

from .models import Address, EmailChallenge, User


class RegisterForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["email", "first_name", "last_name"]
        labels = {"email": _("Email address"), "first_name": _("First name"), "last_name": _("Last name")}

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(label=_("Email address"), max_length=254)

    def clean_username(self):
        return self.cleaned_data["username"].lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.email_verified:
            raise forms.ValidationError(_("Verify your email before signing in."), code="not_verified")


class Login(auth_views.LoginView):
    authentication_form = EmailAuthenticationForm

    def form_valid(self, form):
        result = super().form_valid(form)
        merge_cart(self.request)
        return result


def verified_only(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{resolve_url(settings.LOGIN_URL)}?next={request.path}")
        if not request.user.email_verified:
            return redirect("verify")
        return view(request, *args, **kwargs)

    return wrapped


def otp_digest(user_id, code):
    return salted_hmac("nile.email.challenge", f"{user_id}:{code}", algorithm="sha256").hexdigest()


def issue_challenge(user):
    if not settings.MAIL_READY:
        return False
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        previous = EmailChallenge.objects.filter(user=user).first()
        if previous and previous.created_at > timezone.now() - timedelta(seconds=60):
            return False
        code = f"{secrets.randbelow(1_000_000):06d}"
        EmailChallenge.objects.update_or_create(
            user=user,
            defaults={
                "digest": otp_digest(user.pk, code),
                "expires_at": timezone.now() + timedelta(minutes=10),
                "attempts": 0,
            },
        )
    try:
        send_mail(
            _("Verify your Nile Market email"),
            _("Your verification code: %(code)s") % {"code": code},
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
        )
        return True
    except (OSError, TimeoutError):
        return False


@never_cache
@throttle("signup", 8, 900)
def register(request):
    if request.user.is_authenticated:
        return redirect("account")
    if not settings.MAIL_READY:
        return render(
            request, "form.html", {"heading": _("Registration is temporarily unavailable.")}, status=503
        )
    form = RegisterForm(request.POST or None)
    if settings.VIDEO_DEMO:
        form.fields["phone"] = forms.RegexField(
            r"^[0-9+() -]{6,35}$",
            label="Phone number",
            max_length=35,
            widget=forms.TextInput(attrs={"type": "tel"}),
        )
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        if settings.VIDEO_DEMO and not email.endswith((".test", ".invalid")):
            form.add_error("email", "Use a reserved .test or .invalid address for this walkthrough.")
            return render(
                request, "form.html", {"heading": _("Create account"), "form": form, "submit": _("Continue")}
            )
        try:
            # Do not change an existing user's password or reactivate an account through sign-up.
            with transaction.atomic():
                if User.objects.filter(email=email).exists():
                    return redirect("resend_start")
                user = form.save(commit=False)
                # No attacker-supplied credential survives an unconfirmed sign-up.
                user.set_unusable_password()
                user.save()
        except IntegrityError:
            return redirect("resend_start")
        request.session.cycle_key()
        request.session["verify_user"] = user.pk
        if settings.VIDEO_DEMO:
            request.session["demo_phone"] = form.cleaned_data["phone"]
        if not issue_challenge(user):
            messages.warning(request, _("The email could not be sent. Try sending the code again."))
        return redirect("verify")
    return render(request, "form.html", {"heading": _("Create account"), "form": form, "submit": _("Continue")})


class CodeForm(forms.Form):
    code = forms.RegexField(
        r"^[0-9]{6}$",
        label=_("Verification code"),
        min_length=6,
        max_length=6,
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric", "dir": "ltr"}),
    )


class VerificationStartForm(forms.Form):
    email = forms.EmailField(label=_("Email address"))


@never_cache
@throttle("otp_begin", 5, 900)
def resend_start(request):
    form = VerificationStartForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        request.session.cycle_key()
        user = User.objects.filter(
            email=form.cleaned_data["email"].lower(), is_active=True, email_verified=False
        ).first()
        request.session["verify_user"] = user.pk if user else None
        if user:
            issue_challenge(user)
        messages.info(request, _("If verification is available for this email, a code will be sent."))
        return redirect("verify")
    return render(
        request,
        "form.html",
        {"heading": _("Request a verification code"), "form": form, "submit": _("Send code")},
    )


@never_cache
@throttle("otp_check", 15, 600)
def verify(request):
    form = CodeForm(request.POST or None)
    user_id = request.session.get("verify_user")
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = (
                User.objects.select_for_update()
                .filter(pk=user_id, is_active=True, email_verified=False)
                .first()
            )
            challenge = EmailChallenge.objects.select_for_update().filter(user=user).first() if user else None
            if challenge and challenge.expires_at >= timezone.now() and challenge.attempts < 5:
                if constant_time_compare(challenge.digest, otp_digest(user_id, form.cleaned_data["code"])):
                    challenge.delete()
                    request.session.cycle_key()
                    request.session.pop("verify_user", None)
                    request.session["new_password_user"] = user.pk
                    request.session["new_password_exp"] = int(timezone.now().timestamp()) + 600
                    return redirect("finish_signup")
                challenge.attempts += 1
                challenge.save(update_fields=["attempts"])
        form.add_error("code", _("That code is invalid or expired. Request a new code."))
    return render(request, "verify.html", {"form": form})


@require_POST
@throttle("otp_resend", 5, 900)
def resend(request):
    if user := User.objects.filter(
        pk=request.session.get("verify_user"), is_active=True, email_verified=False
    ).first():
        issue_challenge(user)
    messages.info(request, _("If verification is available for this email, a code will be sent."))
    return redirect("verify")


@never_cache
@throttle("finish_signup", 10, 600)
def finish_signup(request):
    from django.contrib.auth import login
    from django.contrib.auth.forms import SetPasswordForm

    if request.session.get("new_password_exp", 0) < timezone.now().timestamp():
        return redirect("resend_start")
    user_id = request.session.get("new_password_user")
    with transaction.atomic():
        user = User.objects.select_for_update().filter(pk=user_id, is_active=True, email_verified=False).first()
        if not user:
            return redirect("login")
        form = SetPasswordForm(user, request.POST or None)
        if request.method == "POST" and form.is_valid():
            form.save(commit=False)
            user.email_verified = True
            user.save(update_fields=["password", "email_verified"])
            EmailChallenge.objects.filter(user=user).delete()
            request.session.pop("new_password_user", None)
            request.session.pop("new_password_exp", None)
            login(request, user)
            merge_cart(request)
            if settings.VIDEO_DEMO and request.session.pop("demo_phone", None):
                return redirect("checkout")
            return redirect("account")
    return render(
        request, "form.html", {"heading": _("Set your password"), "form": form, "submit": _("Activate account")}
    )


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "order_updates", "support_updates"]
        labels = {
            "first_name": _("First name"),
            "last_name": _("Last name"),
            "order_updates": _("Order update emails"),
            "support_updates": _("Support reply emails"),
        }


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ["label", "recipient", "phone", "street", "city", "region"]
        labels = {
            "label": _("Label"),
            "recipient": _("Recipient"),
            "phone": _("Phone"),
            "street": _("Street address"),
            "city": _("City"),
            "region": _("Region"),
        }


@verified_only
@never_cache
def account(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Profile saved."))
        return redirect("account")
    return render(
        request,
        "account.html",
        {
            "form": form,
            "addresses": request.user.addresses.all(),
            "alerts": request.user.notifications.filter(read_at__isnull=True).order_by("-created_at")[:15],
        },
    )


@verified_only
@never_cache
def address_edit(request, pk=None):
    address = get_object_or_404(Address, user=request.user, pk=pk) if pk else Address(user=request.user)
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("account")
    return render(request, "form.html", {"heading": _("Shipping address"), "form": form, "submit": _("Save")})


@verified_only
@require_POST
def address_delete(request, pk):
    get_object_or_404(Address, user=request.user, pk=pk).delete()
    return redirect("account")


@verified_only
@require_POST
def read_alert(request, pk):
    request.user.notifications.filter(pk=pk, read_at__isnull=True).update(read_at=timezone.now())
    return redirect("account")
