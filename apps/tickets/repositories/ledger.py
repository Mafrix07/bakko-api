"""
Solde de tickets et facturation : SQL paramétré, verrous explicites.

Ordre des verrous (évite tout interblocage) : TOUJOURS le solde de la boutique
(merchant_tickets FOR UPDATE) en premier, puis le scan ou la commande.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from apps.common.sql import execute, fetch_all, fetch_one, fetch_value, require_transaction

from ..services.billing import Split

BillableKind = Literal["scan", "order"]


@dataclass(frozen=True, slots=True)
class BillableRow:
    kind: BillableKind
    id: UUID
    merchant_id: str
    amount: int
    rate: int
    suspended_at: datetime | None
    created_at: datetime


class TicketLedgerRepository(Protocol):
    def lock_balance(self, merchant_id: str) -> int: ...
    def suspended_items(self, merchant_id: str) -> list[BillableRow]: ...
    def charge(self, item: BillableRow, split: Split) -> bool: ...
    def suspend(self, item: BillableRow) -> None: ...
    def credit(self, merchant_id: str, tickets: int, ref_id: UUID) -> int: ...
    def balance(self, merchant_id: str) -> int: ...


class PostgresTicketLedger:
    def lock_balance(self, merchant_id: str) -> int:
        require_transaction()
        execute(
            "insert into merchant_tickets (merchant_id, ticket_balance, updated_at) values (%s, 0, now())"
            " on conflict (merchant_id) do nothing",
            [merchant_id],
        )
        return int(fetch_value("select ticket_balance from merchant_tickets where merchant_id = %s for update", [merchant_id]))

    def balance(self, merchant_id: str) -> int:
        return int(fetch_value("select ticket_balance from merchant_tickets where merchant_id = %s", [merchant_id]) or 0)

    def suspended_items(self, merchant_id: str) -> list[BillableRow]:
        require_transaction()
        scans = fetch_all(
            "select id, merchant_id, amount, rate, suspended_at, created_at from scans"
            " where merchant_id = %s and status = 'suspended_no_tickets' order by suspended_at, created_at, id for update",
            [merchant_id],
        )
        orders = fetch_all(
            "select id, merchant_id, subtotal as amount, rate, suspended_at, created_at from orders"
            " where merchant_id = %s and billing_status = 'suspended_no_tickets' order by suspended_at, created_at, id for update",
            [merchant_id],
        )
        rows = [BillableRow(kind="scan", **r) for r in scans] + [BillableRow(kind="order", **r) for r in orders]
        return sorted(rows, key=lambda r: (r.suspended_at or r.created_at, r.created_at, str(r.id)))

    def charge(self, item: BillableRow, split: Split) -> bool:
        """Débite si le solde suffit, marque l'achat facturé, journalise. False : rien n'a changé."""
        require_transaction()
        balance_after = fetch_value(
            "update merchant_tickets set ticket_balance = ticket_balance - %s, updated_at = now()"
            " where merchant_id = %s and ticket_balance >= %s returning ticket_balance",
            [split.tickets, item.merchant_id, split.tickets],
        )
        if balance_after is None:
            return False
        execute(
            "insert into ticket_movements (merchant_id, delta, balance_after, reason, ref_id, created_at)"
            " values (%s, %s, %s, %s, %s, now())",
            [item.merchant_id, -split.tickets, balance_after, item.kind, item.id],
        )
        if item.kind == "scan":
            updated = execute(
                "update scans set status = 'validated', cashback_gross = %s, platform_fee = %s, tickets_deducted = %s,"
                " decided_at = coalesce(decided_at, now()), suspended_at = null"
                " where id = %s and status in ('pending', 'suspended_no_tickets')",
                [split.gross, split.fee, split.tickets, item.id],
            )
        else:
            updated = execute(
                "update orders set billing_status = 'billed', cashback_gross = %s, platform_fee = %s, tickets_deducted = %s,"
                " suspended_at = null, updated_at = now()"
                " where id = %s and status = 'done' and billing_status in ('pending', 'suspended_no_tickets')",
                [split.gross, split.fee, split.tickets, item.id],
            )
        if updated != 1:
            raise RuntimeError("billing_state_changed")  # annule toute la transaction
        return True

    def suspend(self, item: BillableRow) -> None:
        require_transaction()
        if item.kind == "scan":
            execute(
                "update scans set status = 'suspended_no_tickets', suspended_at = coalesce(suspended_at, now()) where id = %s",
                [item.id],
            )
        else:
            execute(
                "update orders set billing_status = 'suspended_no_tickets', suspended_at = coalesce(suspended_at, now()),"
                " updated_at = now() where id = %s",
                [item.id],
            )

    def credit(self, merchant_id: str, tickets: int, ref_id: UUID) -> int:
        require_transaction()
        balance_after = fetch_value(
            "update merchant_tickets set ticket_balance = ticket_balance + %s, updated_at = now()"
            " where merchant_id = %s returning ticket_balance",
            [tickets, merchant_id],
        )
        execute(
            "insert into ticket_movements (merchant_id, delta, balance_after, reason, ref_id, created_at)"
            " values (%s, %s, %s, 'recharge', %s, now())",
            [merchant_id, tickets, balance_after, ref_id],
        )
        return int(balance_after)


def billable_scan(scan_id: UUID) -> BillableRow | None:
    row = fetch_one("select id, merchant_id, amount, rate, suspended_at, created_at from scans where id = %s", [scan_id])
    return BillableRow(kind="scan", **row) if row else None


def billable_order(order_id: UUID) -> BillableRow | None:
    row = fetch_one(
        "select id, merchant_id, subtotal as amount, rate, suspended_at, created_at from orders where id = %s", [order_id]
    )
    return BillableRow(kind="order", **row) if row else None
