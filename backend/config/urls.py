from accounts import views as a
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib.auth import views as auth_views
from django.urls import include, path, reverse_lazy
from django.views.decorators.http import require_POST
from drf_spectacular.views import SpectacularAPIView
from market import api, language, seo, video_demo
from market import views as m
from market.admin import site
from market.middleware import throttle

assistant = throttle("assistant", 35)(api.AssistantApi.as_view())
auth_mail = throttle("reset_email", 8, 600)
urlpatterns = [
    *(
        [path("admin/demo-verify/", video_demo.staff_verify, name="video_verify_staff")]
        if settings.VIDEO_DEMO
        else []
    ),
    path("", seo.localized_root, name="root"),
    path("healthz/", m.health, name="health"),
    path("robots.txt", seo.robots, name="robots"),
    path("sitemap.xml", seo.sitemap, name="sitemap"),
    path("admin/", site.urls),
    path("i18n/storefront/", language.switch_language, name="switch_language"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="api_schema"),
    path("api/v1/assistant/", assistant, name="api_assistant"),
    path("api/v1/", include(api.urlpatterns)),
    path("payments/stripe/webhook/", m.stripe_webhook, name="stripe_webhook"),
    path("private/<slug:kind>/<int:pk>/", m.private_attachment, name="attachment"),
    path("images/<int:pk>.jpg", m.product_image, name="image"),
]
urlpatterns += i18n_patterns(
    path("", m.home, name="home"),
    path("shop/", m.listing, name="listing"),
    path("department/<slug:department>/", m.listing, name="department"),
    path("products/<slug:slug>/", m.product_detail, name="product"),
    path("products/<slug:slug>/review/", m.review_submit, name="review"),
    path("help/", m.help_center, name="help"),
    path("info/<slug:slug>/", m.policy, name="policy"),
    path("cart/", m.cart, name="cart"),
    path("cart/change/", m.cart_change, name="cart_change"),
    path("checkout/", m.checkout, name="checkout"),
    path("orders/", m.orders, name="orders"),
    path("orders/<uuid:order_id>/", m.order_detail, name="order_detail"),
    path("orders/<uuid:order_id>/pay/", m.pay, name="pay"),
    path("account/", a.account, name="account"),
    path("account/signup/", a.register, name="register"),
    path(
        "account/login/",
        throttle("customer_login", 20, 300)(
            throttle(
                "customer_login_email", 10, 300, identity=lambda req: req.POST.get("username", "").lower()[:254]
            )(a.Login.as_view())
        ),
        name="login",
    ),
    path("account/logout/", require_POST(auth_views.LogoutView.as_view()), name="logout"),
    path("account/verify/", a.verify, name="verify"),
    path("account/verify/resend/", a.resend, name="resend"),
    path("account/verify/request/", a.resend_start, name="resend_start"),
    path("account/activate/", a.finish_signup, name="finish_signup"),
    path(
        "account/reset/",
        auth_mail(auth_views.PasswordResetView.as_view(success_url=reverse_lazy("password_reset_done"))),
        name="password_reset",
    ),
    path("account/reset/sent/", auth_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path(
        "account/reset/<uidb64>/<token>/",
        throttle("reset_confirm", 12, 600)(auth_views.PasswordResetConfirmView.as_view()),
        name="password_reset_confirm",
    ),
    path(
        "account/reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path("account/address/new/", a.address_edit, name="address_new"),
    path("account/address/<int:pk>/", a.address_edit, name="address_edit"),
    path("account/address/<int:pk>/delete/", a.address_delete, name="address_delete"),
    path("account/alert/<int:pk>/read/", a.read_alert, name="read_alert"),
    path("account/wishlist/", m.wishlist, name="wishlist"),
    path("account/wishlist/<slug:slug>/", m.wishlist_change, name="wishlist_change"),
    path("support/", m.tickets, name="tickets"),
    path("support/<uuid:ticket_id>/", m.ticket_detail, name="ticket"),
    path("returns/<uuid:order_id>/<int:pk>/", m.return_create, name="return_create"),
    path("returns/<uuid:return_id>/", m.return_detail, name="return_detail"),
    path("newsletter/", m.newsletter, name="newsletter"),
    path(
        "newsletter/<uuid:token>/confirm/", m.newsletter_manage, {"subscribe": True}, name="newsletter_confirm"
    ),
    path("newsletter/<uuid:token>/unsubscribe/", m.newsletter_manage, name="newsletter_unsubscribe"),
)
