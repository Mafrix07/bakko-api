"""Validation d'un achat par le vendeur : verrou, décision et facturation en une transaction."""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import UUID

from django.db import transaction

from apps.common.clock import Clock
from apps.common.errors import DomainError, HiddenResourceError
from apps.common.notifications import Notifier
from apps.common.pagination import Page, PageRequest
from apps.common.sql import Row
from apps.tickets.repositories.ledger import BillableRow
from apps.tickets.services.settlement import TicketSettlement
from apps.wallet.repositories import WalletRepository

from ..repositories.scans import ScanRepository


class MerchantScanOperations:
    def __init__(
        self, scans: ScanRepository, wallet: WalletRepository, settlement: TicketSettlement,
        notifier: Notifier, clock: Clock,
    ) -> None:
        self._scans = scans
        self._wallet = wallet
        self._settlement = settlement
        self._notifier = notifier
        self._clock = clock

    def recent(self, merchant_id: str, page: PageRequest, since: datetime | None = None) -> Page:
        """La semaine écoulée, plus tous les achats qui attendent des tickets."""
        return self._scans.for_merchant(merchant_id, since or self._clock.now() - timedelta(days=8), page)

    @transaction.atomic
    def decide(self, merchant_id: str, actor_id: UUID, scan_id: UUID, accept: bool) -> Row:
        # Achat d'une autre boutique : même réponse qu'un achat inexistant.
        if self._scans.merchant_of(scan_id) != merchant_id:
            raise HiddenResourceError()
        self._settlement.lock(merchant_id)  # 1er verrou : le solde de tickets
        scan = self._scans.lock(scan_id)  # 2e verrou : l'achat
        if scan["user_id"] == actor_id:
            raise DomainError("own_purchase")
        if scan["status"] not in ("pending", "suspended_no_tickets"):
            return scan  # déjà décidé : idempotent

        if not accept:
            self._scans.mark_refused(scan_id, actor_id)
            self._wallet.refuse_pending_for("scan", scan_id, "Refusé par le vendeur")
            name = self._wallet.merchant_name(merchant_id)
            if scan["user_id"]:
                self._notifier.notify(
                    scan["user_id"], "info", "Achat non validé",
                    f"{name} n'a pas reconnu ce montant. Vérifie avec le vendeur et refais le scan.", "/gains",
                )
            return self._scans.get(scan_id)

        self._scans.mark_decided(scan_id, actor_id)
        target = BillableRow("scan", scan["id"], merchant_id, scan["amount"], scan["rate"], scan["suspended_at"], scan["created_at"])
        if not self._settlement.settle(merchant_id, target):
            self._wallet.set_pending_detail("scan", scan_id, "Validé par le vendeur, crédit en cours")
        return self._scans.get(scan_id)
