"""
Rotation des refresh, avec un court délai de grâce.

Chaque refresh utilisé passe en liste noire. Mais si la RÉPONSE se perd (micro-coupure), le
téléphone n'a que l'ancien : présenté à nouveau dans les JWT_REFRESH_GRACE_SECONDS, il reçoit
exactement le même couple de jetons, sans nouvelle rotation. Après ce délai, ou si le couple
déjà émis a lui-même été tourné ou révoqué, c'est un rejeu : refusé.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from uuid import UUID, uuid4

from django.db import transaction
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import datetime_from_epoch

from apps.common.clock import Clock
from apps.common.errors import NotAuthenticatedError

from ..models import User
from ..repositories.rotations import RotationRepository

logger = logging.getLogger("bakko.security")


class _SignedRefreshToken(RefreshToken):
    """Signature, type et expiration vérifiés ; la liste noire l'est ensuite, sous verrou."""

    def check_blacklist(self) -> None:
        return None


class RefreshRotator:
    def __init__(self, rotations: RotationRepository, clock: Clock, grace: timedelta) -> None:
        self._rotations = rotations
        self._clock = clock
        self._grace = grace

    @transaction.atomic
    def rotate(self, raw: str) -> dict[str, str]:
        try:
            old = _SignedRefreshToken(raw)
        except TokenError:
            raise NotAuthenticatedError() from None
        # Verrou : deux envois simultanés du même refresh passent l'un après l'autre,
        # le second tombe dans le délai de grâce au lieu de créer un deuxième couple.
        state = self._rotations.lock(old["jti"])
        user = User.objects.filter(pk=old.get("sub"), is_active=True).first()
        if state is None or user is None:
            raise NotAuthenticatedError()
        if state["blacklisted"]:
            return self._replay(old["jti"])

        new, access_jti = RefreshToken.for_user(user), uuid4().hex
        self._rotations.record(state["id"], old["jti"], new["jti"], access_jti, user.id, self._clock.now(), self._grace)
        return self._pair(new, access_jti)

    def _replay(self, old_jti: str) -> dict[str, str]:
        done = self._rotations.find(old_jti)
        if done is None or done["blacklisted"] or self._clock.now() - done["rotated_at"] > self._grace:
            logger.warning("refresh_replay_refused")  # ni jeton, ni compte dans les journaux
            raise NotAuthenticatedError()
        return self._pair(_SignedRefreshToken(done["token"]), done["access_jti"])

    @staticmethod
    def _pair(refresh: RefreshToken, access_jti: str) -> dict[str, str]:
        """Entièrement déduit du refresh et de access_jti : l'accès n'est jamais stocké."""
        access = refresh.access_token
        issued_at = datetime_from_epoch(refresh["iat"])
        access["jti"] = access_jti
        access.set_iat(at_time=issued_at)
        access.set_exp(from_time=issued_at)
        return {"access": str(access), "refresh": str(refresh)}


def live_refresh_owner(raw: object) -> UUID | None:
    """Compte d'un refresh authentique et encore utilisable, sinon None (limites anti-abus)."""
    if not isinstance(raw, str):
        return None
    try:
        return UUID(str(RefreshToken(raw).get("sub")))
    except (TokenError, ValueError):
        return None
