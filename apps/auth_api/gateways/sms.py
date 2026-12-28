"""
Passerelle SMS (abstraite). Brancher un fournisseur = une classe qui respecte
SmsGateway, sans toucher au service OTP.
"""

from __future__ import annotations

import sys
from typing import Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.common.errors import DomainError


class SmsGateway(Protocol):
    def send(self, phone: str, message: str) -> None: ...


class ConsoleSmsGateway:
    """Développement uniquement : écrit le SMS dans le terminal, jamais dans les journaux."""

    def __init__(self) -> None:
        if not settings.DEBUG:
            raise ImproperlyConfigured("La passerelle SMS « console » est interdite hors DEBUG.")

    def send(self, phone: str, message: str) -> None:
        sys.stdout.write(f"[SMS dev → +{phone}] {message}\n")


class DisabledSmsGateway:
    """Aucun fournisseur configuré : seuls les numéros de test peuvent se connecter."""

    def send(self, phone: str, message: str) -> None:
        raise DomainError("sms_unavailable")


class MemorySmsGateway:
    """Tests : garde les messages en mémoire."""

    def __init__(self) -> None:
        self.outbox: list[tuple[str, str]] = []

    def send(self, phone: str, message: str) -> None:
        self.outbox.append((phone, message))


def build_sms_gateway() -> SmsGateway:
    name = settings.BAKKO_SMS_GATEWAY
    if name == "console":
        return ConsoleSmsGateway()
    if name == "disabled":
        return DisabledSmsGateway()
    raise ImproperlyConfigured(f"BAKKO_SMS_GATEWAY inconnu : {name}")
