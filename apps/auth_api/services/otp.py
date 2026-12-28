"""Connexion par code SMS : codes hachés (HMAC), 5 essais, 5 minutes, usage unique."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from django.db import transaction

from apps.common.clock import Clock
from apps.common.errors import DomainError, RateLimitedError
from apps.common.phone import normalize_togo_phone

from ..gateways.sms import SmsGateway
from ..repositories.accounts import AccountRepository
from ..repositories.otp import OtpRepository
from .sms_quota import SmsDailyQuota


@dataclass(frozen=True, slots=True)
class OtpPolicy:
    ttl: timedelta
    max_attempts: int
    secret: bytes
    test_codes: dict[str, str]  # vide en production


class OtpService:
    def __init__(
        self, otps: OtpRepository, accounts: AccountRepository, sms: SmsGateway, clock: Clock, policy: OtpPolicy,
        quota: SmsDailyQuota,
    ) -> None:
        self._otps = otps
        self._quota = quota
        self._accounts = accounts
        self._sms = sms
        self._clock = clock
        self._policy = policy

    def request(self, raw_phone: str) -> None:
        """Toujours la même réponse : ne révèle pas si le numéro a déjà un compte."""
        phone = self._phone(raw_phone)
        test_code = self._policy.test_codes.get(phone)
        # Plafond vérifié AVANT d'enregistrer le code : un refus ne remplace pas le code en cours.
        # Les numéros de test n'envoient pas de SMS : ils ne consomment pas le quota.
        if test_code is None and not self._quota.try_consume():
            raise RateLimitedError()
        code = test_code or f"{secrets.randbelow(1_000_000):06d}"
        self._otps.replace(phone, self._hash(phone, code), self._clock.now() + self._policy.ttl)
        if test_code is None:
            self._sms.send(phone, f"Bakko : ton code est {code}. Il expire dans 5 minutes. Ne le partage avec personne.")

    def verify(self, raw_phone: str, code: str) -> UUID:
        phone = self._phone(raw_phone)
        # 1. L'essai est compté AVANT la comparaison, hors transaction : un mauvais code
        #    ne peut pas annuler son propre décompte (anti-bruteforce).
        challenge = self._otps.count_attempt(phone)
        if challenge is None or challenge["expires_at"] < self._clock.now():
            raise DomainError("otp_invalid")
        if challenge["attempts"] > self._policy.max_attempts:
            self._otps.delete(phone)
            raise DomainError("otp_invalid")
        expected = self._hash(phone, code)
        if not hmac.compare_digest(challenge["code_hash"], expected):
            raise DomainError("otp_invalid")
        # 2. Usage unique, même en cas de double envoi simultané.
        with transaction.atomic():
            if not self._otps.consume(phone, expected):
                raise DomainError("otp_invalid")
            user_id = self._accounts.get_or_create_user(phone)
        if user_id is None:
            raise DomainError("otp_invalid")
        return user_id

    def _hash(self, phone: str, code: str) -> str:
        return hmac.new(self._policy.secret, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()

    @staticmethod
    def _phone(raw: str) -> str:
        phone = normalize_togo_phone(raw)
        if phone is None:
            raise DomainError("invalid_phone")
        return phone

