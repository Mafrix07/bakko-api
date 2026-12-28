"""Demande de forfait ou de retrait : montant réservé tout de suite, payé par l'équipe."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from django.db import IntegrityError, transaction

from apps.common.errors import ConflictError, DomainError
from apps.common.money import fmt_f
from apps.common.notifications import Notifier
from apps.common.sql import Row
from apps.wallet.repositories import WalletRepository

from .strategies import PayoutRequest, PayoutStrategyRegistry


@dataclass(frozen=True, slots=True)
class PayoutReceipt:
    entry: Row
    created: bool  # False : renvoi d'une demande déjà reçue, rien n'est débité


class ClientPayoutOperations:
    def __init__(self, wallet: WalletRepository, registry: PayoutStrategyRegistry, notifier: Notifier) -> None:
        self._wallet = wallet
        self._registry = registry
        self._notifier = notifier

    @transaction.atomic
    def request(self, user_id: UUID, req: PayoutRequest) -> PayoutReceipt:
        self._wallet.lock_owner(user_id)  # deux demandes simultanées passent l'une après l'autre
        if req.client_uuid is not None:
            existing = self._wallet.by_client_uuid(req.client_uuid)
            if existing is not None:
                if existing["user_id"] != user_id:
                    raise ConflictError("duplicate_client_uuid")
                return PayoutReceipt(existing, created=False)
        plan = self._registry.get(req.method).plan(req)
        if self._wallet.balance(user_id) < plan.amount:
            raise DomainError("insufficient_balance")
        try:
            with transaction.atomic():
                entry = self._wallet.insert(
                    user_id=user_id, kind=plan.ledger_kind, amount=plan.amount, value=-plan.amount, status="pending",
                    label=plan.label, detail=plan.detail, payout_method=plan.method, client_uuid=req.client_uuid,
                )
        except IntegrityError:
            if req.client_uuid is None or self._wallet.by_client_uuid(req.client_uuid) is None:
                raise
            # Même UUID envoyé au même instant par un AUTRE compte (le verrou est par compte).
            raise ConflictError("duplicate_client_uuid") from None
        self._notifier.notify(user_id, "gain", plan.notice_title, f"{fmt_f(plan.amount)} · {plan.notice_body}", "/gains")
        return PayoutReceipt(entry, created=True)
