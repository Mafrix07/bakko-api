"""
Vues de base. Les routes commerçant et équipe sont « fail-closed » : sans le bon rôle
(ou sans session), elles répondent exactement comme une adresse inexistante (404).
"""

from __future__ import annotations

from rest_framework import exceptions as drf
from rest_framework.views import APIView

from .errors import HiddenResourceError
from .permissions import IsBakkoAdmin, IsClient, IsMerchantStaff


class HiddenAPIView(APIView):
    """Toute erreur d'accès (session absente, rôle manquant) devient une 404 neutre."""

    def handle_exception(self, exc):
        if isinstance(exc, (drf.NotAuthenticated, drf.AuthenticationFailed, drf.PermissionDenied)):
            exc = HiddenResourceError()
        return super().handle_exception(exc)

    def permission_denied(self, request, message=None, code=None):
        raise HiddenResourceError()


class ClientAPIView(APIView):
    permission_classes = [IsClient]


class MerchantAPIView(HiddenAPIView):
    """request.merchant_id est posé par IsMerchantStaff (relu en base à chaque requête)."""

    permission_classes = [IsMerchantStaff]


class AdminAPIView(HiddenAPIView):
    permission_classes = [IsBakkoAdmin]
