import math

from rest_framework import serializers

from apps.common.fields import StrictIntegerField
from apps.common.serializers import ClientResponseSerializer


class OrderPlaceRequestSerializer(serializers.Serializer):
    merchant_id = serializers.RegexField(r"^[A-Za-z0-9_-]{1,40}$")
    items = serializers.DictField(child=StrictIntegerField(min_value=1, max_value=20), allow_empty=False)
    mode = serializers.ChoiceField(choices=["pickup", "delivery"])
    payment = serializers.ChoiceField(choices=["mixx", "flooz", "cash"])
    address = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=200, default=None)
    # Position GPS facultative (livraison) : les deux ensemble, dans les bornes du globe.
    delivery_lat = serializers.FloatField(required=False, allow_null=True, default=None, min_value=-90, max_value=90)
    delivery_lng = serializers.FloatField(required=False, allow_null=True, default=None, min_value=-180, max_value=180)
    delivery_landmark = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=120, default=None)
    # Précision en mètres (entier JSON strict, comme les montants).
    delivery_accuracy_m = StrictIntegerField(required=False, allow_null=True, default=None, min_value=0, max_value=50_000)

    def validate(self, attrs):
        lat, lng = attrs.get("delivery_lat"), attrs.get("delivery_lng")
        if (lat is None) != (lng is None):
            raise serializers.ValidationError({"delivery_lat": "invalid_location"})
        if lat is not None and not (math.isfinite(lat) and math.isfinite(lng)):
            raise serializers.ValidationError({"delivery_lat": "invalid_location"})
        return attrs

    def validate_items(self, value):
        if len(value) > 30:
            raise serializers.ValidationError("too_many_items")
        return value


class OrderLineSerializer(serializers.Serializer):
    productId = serializers.CharField()
    name = serializers.CharField()
    icon = serializers.CharField()
    price = serializers.IntegerField()
    qty = serializers.IntegerField()


class OrderClientResponseSerializer(ClientResponseSerializer):
    id = serializers.UUIDField()
    number = serializers.IntegerField()
    merchant_id = serializers.CharField()
    lines = OrderLineSerializer(many=True)
    subtotal = serializers.IntegerField()
    delivery_fee = serializers.IntegerField()
    total = serializers.IntegerField()
    cashback = serializers.IntegerField()
    mode = serializers.CharField()
    payment = serializers.CharField()
    address = serializers.CharField(allow_null=True)
    delivery_lat = serializers.FloatField(allow_null=True)
    delivery_lng = serializers.FloatField(allow_null=True)
    delivery_landmark = serializers.CharField(allow_null=True)
    delivery_accuracy_m = serializers.IntegerField(allow_null=True)
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class OrderMerchantResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    number = serializers.IntegerField()
    merchant_id = serializers.CharField()
    customer_name = serializers.CharField()
    customer_phone = serializers.CharField(allow_null=True)
    lines = OrderLineSerializer(many=True)
    subtotal = serializers.IntegerField()
    delivery_fee = serializers.IntegerField()
    total = serializers.IntegerField()
    cashback = serializers.IntegerField()
    rate = serializers.IntegerField()
    mode = serializers.CharField()
    payment = serializers.CharField()
    address = serializers.CharField(allow_null=True)
    delivery_lat = serializers.FloatField(allow_null=True)
    delivery_lng = serializers.FloatField(allow_null=True)
    delivery_landmark = serializers.CharField(allow_null=True)
    delivery_accuracy_m = serializers.IntegerField(allow_null=True)
    status = serializers.CharField()
    billing_status = serializers.CharField()
    cashback_gross = serializers.IntegerField()
    platform_fee = serializers.IntegerField()
    tickets_deducted = serializers.IntegerField()
    suspended_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    # Commande remise ou annulée : la boutique n'a plus besoin de savoir où était le client
    # (Loi n°2019-014, minimisation). Adresse et repère restent, pour la comptabilité et les litiges.
    HIDDEN_AFTER = frozenset({"done", "cancelled"})
    LOCATION_FIELDS = ("delivery_lat", "delivery_lng", "delivery_accuracy_m")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if data.get("status") in self.HIDDEN_AFTER:
            for key in self.LOCATION_FIELDS:
                data[key] = None
        return data
