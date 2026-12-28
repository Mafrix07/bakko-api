"""Émission des jetons JWT (simplejwt, rotation + liste noire des refresh)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from rest_framework_simplejwt.tokens import RefreshToken

from ..models import User


class TokenIssuer(Protocol):
    def issue(self, user_id: UUID) -> dict[str, str]: ...


class SimpleJwtIssuer:
    def issue(self, user_id: UUID) -> dict[str, str]:
        refresh = RefreshToken.for_user(User.objects.get(pk=user_id))
        return {"access": str(refresh.access_token), "refresh": str(refresh)}
