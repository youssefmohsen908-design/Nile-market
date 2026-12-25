from django.conf import settings

from .models import Department, Page, StoreSettings
from .services import cart_values


def storefront(request):
    return {
        "walkthrough": settings.VIDEO_DEMO,
        "departments": Department.objects.filter(show_in_nav=True),
        "store": StoreSettings.objects.filter(pk=1).first(),
        "foot_pages": Page.objects.filter(published=True),
        "cart_count": sum(cart_values(request).values()),
    }
