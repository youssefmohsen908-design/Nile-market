from django import forms
from django.utils.translation import gettext_lazy as _

from .formatting import format_money
from .models import Delivery, Order, ReturnRequest, Review, Ticket, TicketMessage
from .services import clean_image


class CheckoutForm(forms.Form):
    key = forms.UUIDField(widget=forms.HiddenInput)
    accepted_total = forms.DecimalField(
        required=False, max_digits=12, decimal_places=2, widget=forms.HiddenInput
    )
    customer_name = forms.CharField(label=_("Full name"), max_length=140)
    email = forms.EmailField(label=_("Email address"))
    phone = forms.RegexField(r"^[0-9+() -]{6,35}$", label=_("Phone"), max_length=35)
    address = forms.CharField(label=_("Street address"), max_length=250)
    city = forms.CharField(label=_("City"), max_length=90)
    region = forms.CharField(label=_("Region"), max_length=90)
    delivery = forms.ModelChoiceField(
        label=_("Delivery method"), queryset=Delivery.objects.none(), empty_label=None
    )
    method = forms.ChoiceField(label=_("Payment method"))
    coupon = forms.SlugField(label=_("Coupon code"), required=False, max_length=50)

    def __init__(self, *args, choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["delivery"].queryset = Delivery.objects.filter(enabled=True)
        self.fields["delivery"].label_from_instance = lambda item: (
            f"{item.name} · {format_money(item.fee, two_decimal=True)}"
        )
        self.fields["method"].choices = [
            (method, label) for method, label in Order.Method.choices if method in choices
        ]


class ImageAttachmentForm:
    def clean_attachment(self):
        file = self.cleaned_data.get("attachment")
        return clean_image(file) if file else None


class TicketForm(ImageAttachmentForm, forms.ModelForm):
    body = forms.CharField(label=_("Message"), max_length=3000, widget=forms.Textarea(attrs={"rows": 4}))
    attachment = forms.FileField(
        label=_("Image attachment"),
        required=False,
        widget=forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
    )

    class Meta:
        model = Ticket
        fields = ["subject"]
        labels = {"subject": _("Subject")}


class ReplyForm(ImageAttachmentForm, forms.ModelForm):
    class Meta:
        model = TicketMessage
        fields = ["body", "attachment"]
        labels = {"body": _("Message"), "attachment": _("Image attachment")}
        widgets = {
            "body": forms.Textarea(attrs={"rows": 3}),
            "attachment": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }


class ReturnForm(ImageAttachmentForm, forms.ModelForm):
    class Meta:
        model = ReturnRequest
        fields = ["reason", "attachment"]
        labels = {"reason": _("Reason"), "attachment": _("Image attachment")}
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
            "attachment": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "body"]
        labels = {"rating": _("Rating"), "body": _("Review")}
        widgets = {"body": forms.Textarea(attrs={"rows": 3})}
