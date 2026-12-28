from rest_framework import serializers

from apps.common.fields import StrictIntegerField, UUID4Field
from apps.wallet.serializers import LedgerEntryClientResponseSerializer


class PayoutRequestSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=["data", "call", "mixx_by_yas", "flooz"])
    amount = StrictIntegerField()
    phone = serializers.CharField(max_length=20)
    operator = serializers.ChoiceField(choices=["yas", "moov"], required=False, allow_null=True, default=None)
    # Clé d'idempotence : à garder pour tous les renvois. Facultative pour les clients plus anciens (PWA).
    client_uuid = UUID4Field(required=False, allow_null=True, default=None)


class PayoutClientResponseSerializer(LedgerEntryClientResponseSerializer):
    pass
