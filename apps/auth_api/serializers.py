from rest_framework import serializers

from apps.common.serializers import ClientResponseSerializer


class OtpRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20)


class OtpVerifyRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20)
    code = serializers.RegexField(r"^\d{6}$")


class TokenPairResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    has_profile = serializers.BooleanField()


class RefreshRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField(max_length=2000)


class RefreshResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class LogoutRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class ProfileRequestSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=30)
    neighborhood = serializers.CharField(max_length=60)
    referral = serializers.CharField(required=False, allow_null=True, allow_blank=True, max_length=20, default=None)


class ProfileResponseSerializer(ClientResponseSerializer):
    first_name = serializers.CharField()
    phone = serializers.CharField()
    neighborhood = serializers.CharField()
    member_no = serializers.IntegerField()
    referral_code = serializers.CharField()
    founder = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class ReferralsResponseSerializer(ClientResponseSerializer):
    invited = serializers.IntegerField()
    active = serializers.IntegerField()


class MeResponseSerializer(ClientResponseSerializer):
    phone = serializers.CharField()
    profile = ProfileResponseSerializer(allow_null=True)
    referrals = ReferralsResponseSerializer(allow_null=True)
    merchant_id = serializers.CharField(allow_null=True)


class DeleteAccountRequestSerializer(serializers.Serializer):
    confirm = serializers.ChoiceField(choices=["SUPPRIMER"])


class _ExportLedgerSerializer(ClientResponseSerializer):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    merchant_id = serializers.CharField(allow_null=True)
    amount = serializers.IntegerField()
    value = serializers.IntegerField()
    status = serializers.CharField()
    label = serializers.CharField()
    detail = serializers.CharField(allow_null=True)
    created_at = serializers.DateTimeField()


class _ExportOrderSerializer(ClientResponseSerializer):
    id = serializers.UUIDField()
    number = serializers.IntegerField()
    merchant_id = serializers.CharField()
    lines = serializers.JSONField()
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


class _ExportScanSerializer(ClientResponseSerializer):
    id = serializers.UUIDField()
    merchant_id = serializers.CharField()
    amount = serializers.IntegerField()
    cashback = serializers.IntegerField()
    status = serializers.CharField()
    mode = serializers.CharField()
    scanned_at_device = serializers.DateTimeField()
    created_at = serializers.DateTimeField()


class _ExportNoticeSerializer(ClientResponseSerializer):
    kind = serializers.CharField()
    title = serializers.CharField()
    body = serializers.CharField()
    read = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class ExportResponseSerializer(ClientResponseSerializer):
    profile = ProfileResponseSerializer(allow_null=True)
    ledger = _ExportLedgerSerializer(many=True)
    orders = _ExportOrderSerializer(many=True)
    scans = _ExportScanSerializer(many=True)
    favorites = serializers.ListField(child=serializers.CharField())
    notices = _ExportNoticeSerializer(many=True)
