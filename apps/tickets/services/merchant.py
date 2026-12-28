"""Tickets côté boutique : solde, historique, demande de recharge."""

from __future__ import annotations

from uuid import UUID

from django.db import transaction

from apps.common.errors import DomainError
from apps.common.phone import normalize_togo_phone

from ..repositories.ledger import TicketLedgerRepository
from ..repositories.orders import TicketOrderRepository
from .billing import Tariff

MAX_TICKETS_PER_ORDER = 100_000
MAX_PENDING_ORDERS = 3


class MerchantTicketOperations:
    def __init__(self, ledger: TicketLedgerRepository, orders: TicketOrderRepository, tariff: Tariff) -> None:
        self._ledger = ledger
        self._orders = orders
        self._tariff = tariff

    def overview(self, merchant_id: str) -> dict:
        return {
            "balance": self._ledger.balance(merchant_id),
            "ticket_value": self._tariff.ticket_value,
            "min_order": self._tariff.min_order,
            "orders": self._orders.for_merchant(merchant_id),
        }

    @transaction.atomic
    def request(self, merchant_id: str, actor_id: UUID, count: int, payment: str, phone: str | None) -> dict:
        if not self._tariff.min_order <= count <= MAX_TICKETS_PER_ORDER:
            raise DomainError("invalid_tickets_count")
        payer = None
        if payment != "cash":
            payer = normalize_togo_phone(phone)
            if payer is None:
                raise DomainError("invalid_phone")
        self._ledger.lock_balance(merchant_id)  # sérialise les demandes d'une même boutique
        if self._orders.pending_count(merchant_id) >= MAX_PENDING_ORDERS:
            raise DomainError("too_many_ticket_orders")
        return self._orders.insert(merchant_id, count, count * self._tariff.ticket_value, payment, payer, actor_id)
