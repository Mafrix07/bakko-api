from rest_framework import serializers


class SessionResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()


class AdminTicketOrderResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    merchant_id = serializers.CharField()
    merchant_name = serializers.CharField()
    tickets_count = serializers.IntegerField()
    amount_xof = serializers.IntegerField()
    payment_method = serializers.CharField()
    payer_phone = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    ticket_balance = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    decided_at = serializers.DateTimeField(allow_null=True)


class AdminTicketOrderDecisionResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    merchant_id = serializers.CharField()
    tickets_count = serializers.IntegerField()
    amount_xof = serializers.IntegerField()
    status = serializers.CharField()
    decided_at = serializers.DateTimeField(allow_null=True)


class AdminPayoutResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    payout_method = serializers.CharField(allow_null=True)
    amount = serializers.IntegerField()
    label = serializers.CharField()
    detail = serializers.CharField(allow_null=True)
    status = serializers.CharField()
    first_name = serializers.CharField(allow_null=True)
    phone = serializers.CharField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class AdminPayoutDecisionResponseSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    amount = serializers.IntegerField()
    status = serializers.CharField()
    detail = serializers.CharField(allow_null=True)
    updated_at = serializers.DateTimeField()


class PayoutDecisionRequestSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["paid", "refused"])
    note = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=140, default=None)


class TicketOrderDecisionRequestSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["validated", "refused"])


class AdminMerchantResponseSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    quarter = serializers.CharField()
    active = serializers.BooleanField()
    rate = serializers.IntegerField()
    ticket_balance = serializers.IntegerField()
    suspended_count = serializers.IntegerField()
    suspended_cashback = serializers.IntegerField()
    suspended_tickets = serializers.IntegerField()


class AdminSuspendedResponseSerializer(serializers.Serializer):
    kind = serializers.CharField()
    id = serializers.UUIDField()
    customer_name = serializers.CharField()
    amount = serializers.IntegerField()
    cashback = serializers.IntegerField()
    tickets = serializers.IntegerField()
    suspended_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
