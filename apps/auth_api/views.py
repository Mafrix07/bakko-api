from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.common.errors import DomainError
from apps.common.throttles import (
    OtpRequestIpThrottle,
    OtpRequestPhoneThrottle,
    OtpVerifyThrottle,
    RefreshIpThrottle,
    RefreshUserThrottle,
)
from config.container import account_operations, otp_service, refresh_rotator, role_resolver, token_issuer

from .serializers import (
    DeleteAccountRequestSerializer,
    ExportResponseSerializer,
    LogoutRequestSerializer,
    MeResponseSerializer,
    OtpRequestSerializer,
    OtpVerifyRequestSerializer,
    ProfileRequestSerializer,
    ProfileResponseSerializer,
    RefreshRequestSerializer,
    RefreshResponseSerializer,
    TokenPairResponseSerializer,
)


class OtpRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OtpRequestIpThrottle, OtpRequestPhoneThrottle]

    def post(self, request):
        req = OtpRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        otp_service().request(req.validated_data["phone"])
        return Response(status=202)


class OtpVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OtpVerifyThrottle]

    def post(self, request):
        req = OtpVerifyRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        user_id = otp_service().verify(req.validated_data["phone"], req.validated_data["code"])
        tokens = token_issuer().issue(user_id)
        data = {**tokens, "has_profile": role_resolver().has_profile(user_id)}
        return Response(TokenPairResponseSerializer(data).data)


class RefreshView(APIView):
    """Rotation : nouveau couple, ancien refresh en liste noire (après un court délai de grâce)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [RefreshIpThrottle, RefreshUserThrottle]

    def post(self, request):
        req = RefreshRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        return Response(RefreshResponseSerializer(refresh_rotator().rotate(req.validated_data["refresh"])).data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        req = LogoutRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        try:
            token = RefreshToken(req.validated_data["refresh"])
            if str(token.get("sub")) != str(request.user.id):
                raise DomainError("invalid_token")
            token.blacklist()
        except TokenError:
            raise DomainError("invalid_token") from None
        return Response(status=204)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(MeResponseSerializer(account_operations().me(request.user.id, request.user.phone)).data)

    def delete(self, request):
        """Suppression du compte (Loi n°2019-014). Confirmation explicite exigée."""
        req = DeleteAccountRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        account_operations().delete(request.user.id)
        return Response(status=204)


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        req = ProfileRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        d = req.validated_data
        profile = account_operations().complete_profile(request.user.id, d["first_name"], d["neighborhood"], d["referral"])
        return Response(ProfileResponseSerializer(profile).data)


class ExportView(APIView):
    """Export minimal de toutes les données personnelles (droit d'accès)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = ExportResponseSerializer(account_operations().export(request.user.id)).data
        return Response(data, headers={"Content-Disposition": 'attachment; filename="bakko-mes-donnees.json"',
                                       "Cache-Control": "no-store"})
