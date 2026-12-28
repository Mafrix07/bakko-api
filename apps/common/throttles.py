"""Limites anti-abus : par IP, par numéro (OTP) et par compte (scans, retraits)."""

from __future__ import annotations

from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle

from .phone import normalize_togo_phone


class OtpRequestIpThrottle(SimpleRateThrottle):
    scope = "otp_request_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class OtpRequestPhoneThrottle(SimpleRateThrottle):
    """Empêche d'inonder un même numéro de SMS, quelle que soit l'IP."""

    scope = "otp_request_phone"

    def get_cache_key(self, request, view):
        data = request.data if isinstance(request.data, dict) else {}
        phone = normalize_togo_phone(str(data.get("phone", "")))
        return self.cache_format % {"scope": self.scope, "ident": phone} if phone else None


class OtpVerifyThrottle(SimpleRateThrottle):
    scope = "otp_verify"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class RefreshIpThrottle(SimpleRateThrottle):
    """Filet de sécurité, large : des centaines de clients mobiles partagent une même IP."""

    scope = "refresh_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class RefreshUserThrottle(SimpleRateThrottle):
    """
    Par compte, lu dans un refresh dont la signature est vérifiée et qui n'est pas révoqué :
    un jeton forgé ou périmé ne peut pas épuiser la limite de quelqu'un d'autre.
    """

    scope = "refresh_user"

    def get_cache_key(self, request, view):
        from apps.auth_api.services.rotation import live_refresh_owner

        data = request.data if isinstance(request.data, dict) else {}
        user_id = live_refresh_owner(data.get("refresh"))
        return self.cache_format % {"scope": self.scope, "ident": user_id} if user_id else None


class ScanSubmitThrottle(UserRateThrottle):
    scope = "scan_submit"


class PayoutRequestThrottle(UserRateThrottle):
    scope = "payout_request"
