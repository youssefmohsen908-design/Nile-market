from django.core.exceptions import ValidationError
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.utils.translation import override
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import assistant
from .models import Category, Order, Product
from .services import cart_values, catalog, change_cart, snapshot


class ProductSerializer(serializers.ModelSerializer):
    available = serializers.BooleanField()
    url = serializers.SerializerMethodField()

    def get_url(self, obj) -> str:
        return reverse("product", args=[obj.slug])

    class Meta:
        model = Product
        fields = ("slug", "name", "description", "price", "previous_price", "currency", "available", "url")


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("slug", "name")


class OrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ("public_id", "status", "method", "currency", "total", "created_at", "tracking")


class ProductList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = ProductSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "language",
                str,
                enum=["ar", "en"],
                description="Override the product text language for storefront suggestions.",
            )
        ]
    )
    def get(self, request, *args, **kwargs):
        storefront_language = request.query_params.get("language")
        if storefront_language in {"ar", "en"}:
            with override(storefront_language):
                response = super().get(request, *args, **kwargs)
            response["Content-Language"] = storefront_language
            return response
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        try:
            return catalog(self.request.query_params)
        except ValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc


class ProductDetail(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = ProductSerializer
    lookup_field = "slug"

    def get_queryset(self):
        return catalog({})


class CategoryList(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = CategorySerializer
    queryset = Category.objects.order_by("pk")


class OrderList(generics.ListAPIView):
    serializer_class = OrderSerializer

    def get_queryset(self):
        user = self.request.user
        return (
            Order.objects.filter(user=user)
            if user.is_authenticated and user.email_verified
            else Order.objects.none()
        )


class OrderDetail(generics.RetrieveAPIView):
    serializer_class = OrderSerializer
    lookup_field = "public_id"

    def get_queryset(self):
        user = self.request.user
        return (
            Order.objects.filter(user=user)
            if user.is_authenticated and user.email_verified
            else Order.objects.none()
        )


class CartInput(serializers.Serializer):
    variant = serializers.IntegerField(min_value=1, max_value=10**18 - 1)
    quantity = serializers.IntegerField(min_value=0, max_value=99)


class CartLineOutput(CartInput):
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()


class CartApi(APIView):
    @extend_schema(responses=CartLineOutput(many=True))
    def get(self, request):
        return Response(
            [
                {
                    "variant": variant.pk,
                    "quantity": qty,
                    "unit_price": str(variant.product.price),
                    "currency": variant.product.currency,
                }
                for variant, qty in snapshot(cart_values(request))
            ],
            headers={"Cache-Control": "private, no-store"},
        )

    @extend_schema(request=CartInput, responses=CartLineOutput(many=True))
    def post(self, request):
        data = CartInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            change_cart(request, data.validated_data["variant"], data.validated_data["quantity"])
        except ValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return self.get(request)


class AssistantInput(serializers.Serializer):
    message = serializers.CharField(max_length=400, trim_whitespace=True)
    language = serializers.ChoiceField(choices=("ar", "en"), required=False)


class AssistantLink(serializers.Serializer):
    title = serializers.CharField()
    url = serializers.CharField()


class AssistantOutput(serializers.Serializer):
    reply = serializers.CharField()
    language = serializers.CharField()
    links = AssistantLink(many=True)


@method_decorator(csrf_protect, name="dispatch")
class AssistantApi(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=AssistantInput, responses=AssistantOutput)
    def post(self, request):
        # Dispatch is protected even for anonymous session-mutating requests.
        data = AssistantInput(data=request.data)
        data.is_valid(raise_exception=True)
        return Response(
            assistant.answer(request, data.validated_data["message"], data.validated_data.get("language")),
            headers={"Cache-Control": "private, no-store"},
        )


urlpatterns = [
    path("products/", ProductList.as_view(), name="api_products"),
    path("products/<slug:slug>/", ProductDetail.as_view(), name="api_product"),
    path("categories/", CategoryList.as_view(), name="api_categories"),
    path("orders/", OrderList.as_view(), name="api_orders"),
    path("orders/<uuid:public_id>/", OrderDetail.as_view(), name="api_order"),
    path("cart/", CartApi.as_view(), name="api_cart"),
]
