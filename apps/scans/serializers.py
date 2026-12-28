"""DTO des scans : requête et réponses séparées, client ≠ commerçant."""

from rest_framework import serializers

from apps.common.fields import StrictIntegerField, UUID4Field
from apps.common.serializers import ClientResponseSerializer


class ScanSubmitRequestSerializer(serializers.Serializer):
    code = serializers.RegexField(r"^[A-Za-z0-9_-]{1,40}$")
    amount = StrictIntegerField()  # bornes métier vérifiées par le service (invalid_amount)
    client_uuid = UUID4Field()
    mode = serializers.ChoiceField(choices=["ONLINE", "OFFLINE"], default="ONLINE")
    scanned_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    payment = serializers.ChoiceField(choices=["mixx", "flooz", "cash"], required=False, allow_null=True, default=None)
    # Paramètre s d'un QR signé. Absent : chevalet /s/<code> ou code tapé, toujours acceptés.
    signature = serializers.CharField(required=False, allow_null=True, default=None, max_length=128)


class ScanClientResponseSerializer(ClientResponseSerializer):
    """Le gain du client (ligne du grand livre), sans aucun détail de facturation."""

    id = serializers.UUIDField()
    scan_id = serializers.UUIDField()
    kind = serializers.CharField()
    merchant_id = serializers.CharField()
    amount = serializers.IntegerField()
    value = serializers.IntegerField()
    status = serializers.CharField()
    label = serializers.CharField()
    detail = serializers.CharField(allow_null=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ScanDecisionRequestSerializer(serializers.Serializer):
    accept = serializers.BooleanField()


class ScanMerchantResponseSerializer(serializers.Serializer):
    """Vue de la boutique : elle voit ce que l'achat lui coûte."""

    id = serializers.UUIDField()
    merchant_id = serializers.CharField()
    customer_name = serializers.CharField()
    amount = serializers.IntegerField()
    cashback = serializers.IntegerField()
    rate = serializers.IntegerField()
    status = serializers.CharField()
    new_customer = serializers.BooleanField()
    mode = serializers.CharField()
    payment_method = serializers.CharField(allow_null=True)
    scanned_at_device = serializers.DateTimeField()
    created_at = serializers.DateTimeField()
    decided_at = serializers.DateTimeField(allow_null=True)
    suspended_at = serializers.DateTimeField(allow_null=True)
    cashback_gross = serializers.IntegerField()
    platform_fee = serializers.IntegerField()
    tickets_deducted = serializers.IntegerField()


class ScanMerchantPageResponseSerializer(serializers.Serializer):
    results = ScanMerchantResponseSerializer(many=True)
    next_cursor = serializers.CharField(allow_null=True)  # null : dernière page
