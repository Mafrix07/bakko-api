from rest_framework import serializers

from apps.common.fields import StrictIntegerField


class TicketPurchaseRequestSerializer(serializers.Serializer):
    count = StrictIntegerField()
    payment = serializers.ChoiceField(choices=["mixx", "flooz", "cash"])
    payer_phone = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=20, default=None)


class TicketOrderMerchantResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    merchant_id = serializers.CharField()
    tickets_count = serializers.IntegerField()
    amount_xof = serializers.IntegerField()
    payment_method = serializers.CharField()
    status = serializers.CharField()
    created_at = serializers.DateTimeField()
    decided_at = serializers.DateTimeField(allow_null=True)


class TicketOverviewResponseSerializer(serializers.Serializer):
    balance = serializers.IntegerField()
    ticket_value = serializers.IntegerField()
    min_order = serializers.IntegerField()
    orders = TicketOrderMerchantResponseSerializer(many=True)
