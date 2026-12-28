"""
Facturation d'un achat validé et reprise FIFO. Même règle pour le scan (validation
vendeur) et la commande (remise) : les achats en attente passent d'abord, du plus
ancien au plus récent, et la reprise s'arrête au premier qui ne passe pas.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from apps.common.sql import require_transaction

from ..repositories.ledger import BillableKind, BillableRow, TicketLedgerRepository
from .billing import BillableItem, Tariff, plan_settlement, split_of


class GainCreditor(Protocol):
    """Crédite le gain du client lié à l'achat (implémenté par l'app wallet)."""

    def credit_for(self, kind: BillableKind, ref_id: UUID) -> None: ...


class TicketSettlement:
    def __init__(self, ledger: TicketLedgerRepository, gains: GainCreditor, tariff: Tariff) -> None:
        self._ledger = ledger
        self._gains = gains
        self._tariff = tariff

    def lock(self, merchant_id: str) -> int:
        """À appeler EN PREMIER dans la transaction (ordre des verrous)."""
        return self._ledger.lock_balance(merchant_id)

    def settle(self, merchant_id: str, target: BillableRow | None = None) -> bool:
        """
        Reprend la file puis tente la cible. Le verrou du solde doit déjà être pris.
        Renvoie True si la cible est facturée (ou s'il n'y a pas de cible).
        """
        require_transaction()
        balance = self._ledger.lock_balance(merchant_id)  # ré-entrant : même transaction
        waiting = self._ledger.suspended_items(merchant_id)
        by_id = {row.id: row for row in waiting}
        if target is not None:
            by_id.setdefault(target.id, target)

        plan = plan_settlement(
            balance,
            [self._item(row) for row in waiting],
            self._item(target) if target is not None else None,
        )
        for item_id in plan.billed:
            row = by_id[item_id]
            if not self._ledger.charge(row, split_of(row.amount, row.rate, self._tariff)):
                raise RuntimeError("ticket_balance_changed")  # impossible sous verrou : on annule tout
            self._gains.credit_for(row.kind, row.id)

        if target is not None and plan.target_waits:
            self._ledger.suspend(target)
            return False
        return True

    def credit_and_resume(self, merchant_id: str, tickets: int, ref_id: UUID) -> int:
        """Recharge validée : crédit du solde puis reprise FIFO. Renvoie le nouveau solde."""
        require_transaction()
        self._ledger.lock_balance(merchant_id)
        self._ledger.credit(merchant_id, tickets, ref_id)
        self.settle(merchant_id)
        return self._ledger.balance(merchant_id)

    def _item(self, row: BillableRow) -> BillableItem:
        at = row.suspended_at or row.created_at
        return BillableItem(
            id=row.id,
            tickets=split_of(row.amount, row.rate, self._tariff).tickets,
            order_key=(at, row.created_at, str(row.id)),
        )
