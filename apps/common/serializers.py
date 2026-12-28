"""
Base des DTO de réponse côté client : interdit, dès la définition de la classe, tout
champ de facturation (cashback brut, commission, tickets débités).
"""

from __future__ import annotations

from rest_framework import serializers

FORBIDDEN_CLIENT_FIELDS = frozenset({"cashback_gross", "platform_fee", "tickets_deducted", "client_share"})


class ClientResponseSerializer(serializers.Serializer):
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        declared = set(getattr(cls, "_declared_fields", {}))
        leaked = declared & FORBIDDEN_CLIENT_FIELDS
        if leaked:
            raise TypeError(f"{cls.__name__} expose un champ réservé : {sorted(leaked)}")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        for key in FORBIDDEN_CLIENT_FIELDS:
            data.pop(key, None)  # ceinture et bretelles
        return data
