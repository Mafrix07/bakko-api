"""
Opérations de l'équipe Bakko. Chaque décision est atomique et journalisée.
L'accès est vérifié en amont (IsBakkoAdmin, relu en base) ; ces services ne sont
jamais branchés sur une route client ou commerçant.
"""

from __future__ import annotations

from uuid import UUID

from django.db import transaction

from apps.common.errors import DomainError
from apps.common.money import fmt_f
from apps.common.notifications import Notifier
from apps.common.sql import Row
from apps.tickets.repositories.orders import TicketOrderRepository
from apps.tickets.services.billing import Tariff, split_of
from apps.tickets.services.settlement import TicketSettlement

from ..repositories.admin import AdminRepository


class AdminOperations:
    def __init__(self, admin: AdminRepository, ticket_orders: TicketOrderRepository, settlement: TicketSettlement,
                 notifier: Notifier, tariff: Tariff) -> None:
        self._admin = admin
        self._ticket_orders = ticket_orders
        self._settlement = settlement
        self._notifier = notifier
        self._tariff = tariff

    # -- Recharges de tickets ------------------------------------------------

    def ticket_orders(self, history: bool = False, limit: int = 100) -> list[Row]:
        return self._ticket_orders.listing("history" if history else None, limit)

    @transaction.atomic
    def validate_ticket_order(self, admin_id: UUID, order_id: UUID) -> Row:
        """Paiement reçu : tickets crédités, puis reprise FIFO des achats bloqués."""
        merchant_id = self._ticket_orders.merchant_of(order_id)
        if merchant_id is None:
            raise DomainError("unknown_ticket_order")
        self._settlement.lock(merchant_id)  # 1er verrou : le solde
        order = self._ticket_orders.lock(order_id)
        if order["status"] != "pending":
            return order  # idempotent
        order = self._ticket_orders.decide(order_id, "validated", admin_id)
        self._settlement.credit_and_resume(merchant_id, order["tickets_count"], order_id)
        self._admin.log(admin_id, "ticket_order_validated", str(order_id))
        return order

    @transaction.atomic
    def refuse_ticket_order(self, admin_id: UUID, order_id: UUID) -> Row:
        if self._ticket_orders.merchant_of(order_id) is None:
            raise DomainError("unknown_ticket_order")
        order = self._ticket_orders.lock(order_id)
        if order["status"] != "pending":
            return order
        order = self._ticket_orders.decide(order_id, "refused", admin_id)
        self._admin.log(admin_id, "ticket_order_refused", str(order_id))
        return order

    # -- Forfaits et retraits -------------------------------------------------

    def payouts(self, history: bool = False, limit: int = 100) -> list[Row]:
        return self._admin.payouts(history, limit)

    @transaction.atomic
    def mark_payout_paid(self, admin_id: UUID, entry_id: UUID, reference: str | None) -> Row:
        entry = self._admin.lock_payout(entry_id)
        if entry is None:
            raise DomainError("unknown_payout")
        if entry["status"] != "pending":
            return entry
        ref = (reference or "").strip()[:60] or None
        detail = (entry["detail"] or "") + (f" · réf. {ref}" if ref else "")
        entry = self._admin.decide_payout(entry_id, "validated", detail)
        if entry["kind"] == "redeem":
            self._notifier.notify(entry["user_id"], "gain", f"{entry['label']} envoyé",
                                  f"{fmt_f(entry['amount'])} : ton forfait est activé. Profite bien !", "/gains")
        else:
            self._notifier.notify(entry["user_id"], "gain", f"{fmt_f(entry['amount'])} envoyés",
                                  f"Ton {entry['label'].lower()} est arrivé.", "/gains")
        self._admin.log(admin_id, "payout_paid", str(entry_id), ref)
        return entry

    @transaction.atomic
    def refuse_payout(self, admin_id: UUID, entry_id: UUID, reason: str | None) -> Row:
        """Refusé : la ligne passe en « refused », le montant revient sur le solde du client."""
        entry = self._admin.lock_payout(entry_id)
        if entry is None:
            raise DomainError("unknown_payout")
        if entry["status"] != "pending":
            return entry
        why = (reason or "").strip()[:140] or None
        entry = self._admin.decide_payout(entry_id, "refused", f"Refusé : {why}" if why else "Refusé par Bakko")
        self._notifier.notify(entry["user_id"], "info", f"{entry['label']} non effectué",
                              f"{fmt_f(entry['amount'])} sont revenus sur ton solde." + (f" Motif : {why}" if why else ""),
                              "/gains")
        self._admin.log(admin_id, "payout_refused", str(entry_id), why)
        return entry

    # -- Commerçants --------------------------------------------------------

    def merchants(self) -> list[Row]:
        rows = []
        for row in self._admin.merchants():
            amounts, rates = row.pop("suspended_amounts") or [], row.pop("suspended_rates") or []
            row["suspended_tickets"] = sum(split_of(a, r, self._tariff).tickets for a, r in zip(amounts, rates, strict=True))
            rows.append(row)
        return rows

    def suspended(self, merchant_id: str) -> list[Row]:
        rows = self._admin.suspended(merchant_id)
        for row in rows:
            row["tickets"] = split_of(row["amount"], row["rate"], self._tariff).tickets
        return rows
