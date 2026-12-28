"""DTO publics du catalogue : champs listés un à un (jamais « __all__ »)."""

from rest_framework import serializers


class CategoryResponseSerializer(serializers.Serializer):
    id = serializers.CharField()
    label = serializers.CharField()
    icon = serializers.CharField()
    tint = serializers.CharField()
    accent = serializers.CharField()
    sort = serializers.IntegerField()


class NeighborhoodResponseSerializer(serializers.Serializer):
    name = serializers.CharField()
    lat = serializers.FloatField()
    lng = serializers.FloatField()


class MerchantPublicResponseSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    category_id = serializers.CharField()
    quarter = serializers.CharField()
    address = serializers.CharField()
    lat = serializers.FloatField(allow_null=True)
    lng = serializers.FloatField(allow_null=True)
    rate = serializers.IntegerField()
    boost_rate = serializers.IntegerField(allow_null=True)
    boost_label = serializers.CharField(allow_null=True)
    rating = serializers.DecimalField(max_digits=2, decimal_places=1, coerce_to_string=False)
    reviews = serializers.IntegerField()
    photo_url = serializers.CharField(allow_null=True)
    icon = serializers.CharField()
    tagline = serializers.CharField()
    hours = serializers.CharField()
    closes_at = serializers.CharField()
    code = serializers.CharField()
    orderable = serializers.BooleanField()
    delivery_fee = serializers.IntegerField(allow_null=True)
    delivery_eta = serializers.CharField(allow_null=True)
    pickup_eta = serializers.CharField(allow_null=True)
    phone = serializers.CharField()
    is_new = serializers.BooleanField()


class ProductResponseSerializer(serializers.Serializer):
    id = serializers.CharField()
    merchant_id = serializers.CharField()
    name = serializers.CharField()
    price = serializers.IntegerField()
    icon = serializers.CharField()
    description = serializers.CharField(allow_null=True)
    popular = serializers.BooleanField()
    available = serializers.BooleanField()
    sort = serializers.IntegerField()


class CatalogResponseSerializer(serializers.Serializer):
    categories = CategoryResponseSerializer(many=True)
    neighborhoods = NeighborhoodResponseSerializer(many=True)
    merchants = MerchantPublicResponseSerializer(many=True)
    products = ProductResponseSerializer(many=True)


class FavoriteRequestSerializer(serializers.Serializer):
    on = serializers.BooleanField()


class ShopResponseSerializer(MerchantPublicResponseSerializer):
    active = serializers.BooleanField()


class ProductAvailabilityResponseSerializer(serializers.Serializer):
    id = serializers.CharField()
    available = serializers.BooleanField()


class MerchantQrResponseSerializer(serializers.Serializer):
    merchant_id = serializers.CharField()
    code = serializers.CharField()
    url = serializers.CharField()
