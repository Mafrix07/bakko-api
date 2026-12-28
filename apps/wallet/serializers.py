"""DTO de réponse du portefeuille client (aucun champ de facturation)."""

from rest_framework import serializers

from apps.common.serializers import ClientResponseSerializer


class LedgerEntryClientResponseSerializer(ClientResponseSerializer):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    merchant_id = serializers.CharField(allow_null=True)
    amount = serializers.IntegerField()
    value = serializers.IntegerField()
    status = serializers.CharField()
    label = serializers.CharField()
    detail = serializers.CharField(allow_null=True)
    scan_id = serializers.UUIDField(allow_null=True)
    order_id = serializers.UUIDField(allow_null=True)
    celebrated = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class WalletResponseSerializer(ClientResponseSerializer):
    balance = serializers.IntegerField()
    pending_gains = serializers.IntegerField()
    entries = LedgerEntryClientResponseSerializer(many=True)
    next_cursor = serializers.CharField(allow_null=True)  # null : dernière page


class NoticeResponseSerializer(ClientResponseSerializer):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    title = serializers.CharField()
    body = serializers.CharField()
    link = serializers.CharField(allow_null=True)
    read = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class CelebratedRequestSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), max_length=100)
