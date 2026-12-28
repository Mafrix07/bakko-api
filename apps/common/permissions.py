"""
Rôles relus en base à chaque requête (jamais déduits du seul jeton) :
  client   : compte connecté avec un profil complet ;
  merchant : numéro inscrit dans merchant_staff d'une boutique active ;
  admin    : ligne dans admin_grants (aucune route ne l'écrit : commande `grant_admin`).
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission

from .roles import RoleResolver


class IsClient(BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and RoleResolver().has_profile(user.id))


class IsMerchantStaff(BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        merchant_id = RoleResolver().merchant_of(user.phone)
        if merchant_id is None:
            return False
        request.merchant_id = merchant_id
        return True


class IsBakkoAdmin(BasePermission):
    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and RoleResolver().is_admin(user.id))
