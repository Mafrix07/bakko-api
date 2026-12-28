from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.views import ClientAPIView, MerchantAPIView
from config.container import catalog_operations, merchant_qr_operations, merchant_shop_operations

from .serializers import (
    CatalogResponseSerializer,
    FavoriteRequestSerializer,
    MerchantQrResponseSerializer,
    ProductAvailabilityResponseSerializer,
    ShopResponseSerializer,
)


class CatalogView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        data = CatalogResponseSerializer(catalog_operations().snapshot()).data
        return Response(data, headers={"Cache-Control": "public, max-age=60"})


class FavoritesView(ClientAPIView):
    def get(self, request):
        return Response(catalog_operations().favorites(request.user.id))


class FavoriteView(ClientAPIView):
    def post(self, request, merchant_id):
        req = FavoriteRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        catalog_operations().set_favorite(request.user.id, merchant_id, req.validated_data["on"])
        return Response(status=204)


class MerchantShopView(MerchantAPIView):
    def get(self, request):
        return Response(ShopResponseSerializer(merchant_shop_operations().shop(request.merchant_id)).data)


class MerchantQrView(MerchantAPIView):
    """QR signé de SA boutique : la boutique vient du rôle, jamais de la requête."""

    def get(self, request):
        return Response(MerchantQrResponseSerializer(merchant_qr_operations().signed(request.merchant_id)).data)


class MerchantProductToggleView(MerchantAPIView):
    def post(self, request, product_id):
        product = merchant_shop_operations().toggle_product(request.merchant_id, product_id)
        return Response(ProductAvailabilityResponseSerializer(product).data)
