"""Scan côté client : idempotent (client_uuid) et possible hors connexion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from django.db import transaction

from apps.catalog.repositories import MerchantDirectory
from apps.common.clock import Clock
from apps.common.errors import ConflictError, DomainError
from apps.common.sql import Row
from apps.tickets.services.billing import cashback_of
from apps.wallet.repositories import WalletRepository

from ..repositories.scans import ScanRepository
from .rules import ScanRules


class ProfileReader(Protocol):
    def first_name(self, user_id: UUID) -> str | None: ...


class QrVerifier(Protocol):
    def verify(self, merchant_id: str, code: str, signature: str) -> bool: ...


class StaffResolver(Protocol):
    def merchant_of(self, phone: str) -> str | None: ...


@dataclass(frozen=True, slots=True)
class ScanSubmission:
    code: str
    amount: int
    client_uuid: UUID
    mode: Literal["ONLINE", "OFFLINE"] = "ONLINE"
    scanned_at: datetime | None = None
    payment: Literal["mixx", "flooz", "cash"] | None = None
    signature: str | None = None  # QR signé ; None : chevalet /s/<code> ou code tapé


@dataclass(frozen=True, slots=True)
class ScanReceipt:
    entry: Row  # ligne du grand livre (gain en attente)
    created: bool  # False : renvoi d'un scan déjà reçu


class ClientScanOperations:
    def __init__(
        self,
        scans: ScanRepository,
        wallet: WalletRepository,
        merchants: MerchantDirectory,
        profiles: ProfileReader,
        staff: StaffResolver,
        clock: Clock,
        rules: ScanRules,
        qr: QrVerifier,
    ) -> None:
        self._scans = scans
        self._wallet = wallet
        self._merchants = merchants
        self._profiles = profiles
        self._staff = staff
        self._clock = clock
        self._rules = rules
        self._qr = qr

    @transaction.atomic
    def submit(self, user_id: UUID, phone: str, sub: ScanSubmission) -> ScanReceipt:
        # Déjà reçu (renvoi après une coupure) : la même ligne, rien de plus.
        existing = self._scans.by_client_uuid(sub.client_uuid)
        if existing is not None:
            return self._replay(existing, user_id)

        first_name = self._profiles.first_name(user_id)
        if first_name is None:
            raise DomainError("no_profile")
        merchant = self._merchants.find_active(sub.code)
        if merchant is None:
            raise DomainError("unknown_merchant")
        if sub.signature is not None and not self._qr.verify(merchant.id, merchant.code, sub.signature):
            raise DomainError("invalid_qr")
        if not self._rules.min_amount <= sub.amount <= self._rules.max_amount:
            raise DomainError("invalid_amount")
        if self._staff.merchant_of(phone) == merchant.id:
            raise DomainError("own_purchase")
        if sub.mode == "OFFLINE" and sub.scanned_at is None:
            raise DomainError("invalid_offline_scan")

        # L'horloge du téléphone peut mentir : jamais dans le futur, jamais trop vieux.
        now = self._clock.now()
        at = min(sub.scanned_at or now, now)
        if at < now - self._rules.offline_max_age:
            raise DomainError("scan_too_old")
        if self._scans.recent_pending_count(user_id, now - self._rules.pending_window) >= self._rules.pending_limit:
            raise DomainError("too_many_pending")

        rate = merchant.effective_rate
        scan = self._scans.insert_if_absent(
            merchant_id=merchant.id, user_id=user_id, customer_name=first_name, amount=sub.amount,
            cashback=cashback_of(sub.amount, rate), rate=rate,
            new_customer=not self._scans.is_returning_customer(user_id, merchant.id),
            mode=sub.mode, payment_method=sub.payment, client_uuid=sub.client_uuid, scanned_at_device=at,
        )
        if scan is None:
            # Deux envois du même scan au même instant : le premier gagne.
            return self._replay(self._scans.by_client_uuid(sub.client_uuid), user_id)

        entry = self._wallet.insert(
            user_id=user_id, kind="purchase", merchant_id=merchant.id, amount=sub.amount, value=scan["cashback"],
            status="pending", label=merchant.name, scan_id=scan["id"],
            detail="Scanné hors connexion, en attente du vendeur" if sub.mode == "OFFLINE"
            else "En attente de validation du vendeur",
        )
        return ScanReceipt(entry=entry, created=True)

    def _replay(self, scan: Row | None, user_id: UUID) -> ScanReceipt:
        if scan is None or scan["user_id"] != user_id:
            raise ConflictError("duplicate_client_uuid")
        entry = self._wallet.by_ref("scan", scan["id"])
        if entry is None:
            raise ConflictError("duplicate_client_uuid")
        return ScanReceipt(entry=entry, created=False)
