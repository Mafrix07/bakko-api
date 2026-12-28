"""Lectures et écritures de l'équipe Bakko (SQL paramétré)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from apps.common.sql import Row, execute, fetch_all, fetch_one, require_transaction
from apps.wallet.repositories.ledger import LEDGER_COLUMNS


class AdminRepository(Protocol):
    def log(self, admin_id: UUID, action: str, target: str, note: str | None = None) -> None: ...
    def payouts(self, history: bool, limit: int) -> list[Row]: ...
    def lock_payout(self, entry_id: UUID) -> Row | None: ...
    def decide_payout(self, entry_id: UUID, status: str, detail: str) -> Row: ...
    def merchants(self) -> list[Row]: ...
    def suspended(self, merchant_id: str) -> list[Row]: ...


class PostgresAdminRepository:
    def log(self, admin_id, action, target, note=None):
        execute(
            "insert into admin_actions (admin_id, action, target, note, created_at) values (%s, %s, %s, %s, now())",
            [admin_id, action, target, note],
        )

    def payouts(self, history, limit):
        return fetch_all(
            f"""
            select l.id, l.kind, l.payout_method, l.amount, l.label, l.detail, l.status, l.created_at, l.updated_at,
                   p.first_name, u.phone
            from ledger l
            join users u on u.id = l.user_id
            left join profiles p on p.user_id = l.user_id
            where l.kind in ('redeem', 'withdraw') and ((not %s and l.status = 'pending') or (%s and l.status <> 'pending'))
            order by case when l.status = 'pending' then l.created_at end asc, l.updated_at desc
            limit %s
            """,
            [history, history, max(1, min(limit, 200))],
        )

    def lock_payout(self, entry_id):
        require_transaction()
        return fetch_one(
            f"select {LEDGER_COLUMNS} from ledger where id = %s and kind in ('redeem', 'withdraw') for update", [entry_id]
        )

    def decide_payout(self, entry_id, status, detail):
        row = fetch_one(
            f"update ledger set status = %s, detail = %s, updated_at = now() where id = %s returning {LEDGER_COLUMNS}",
            [status, detail, entry_id],
        )
        assert row is not None
        return row

    def merchants(self):
        return fetch_all(
            """
            with s as (
              select merchant_id, id, amount, rate, cashback from scans where status = 'suspended_no_tickets'
              union all
              select merchant_id, id, subtotal, rate, cashback from orders where billing_status = 'suspended_no_tickets'
            )
            select m.id, m.name, m.quarter, m.active, coalesce(m.boost_rate, m.rate) as rate,
                   coalesce(t.ticket_balance, 0) as ticket_balance,
                   count(s.id)::int as suspended_count,
                   coalesce(sum(s.cashback), 0)::int as suspended_cashback,
                   array_remove(array_agg(s.amount), null) as suspended_amounts,
                   array_remove(array_agg(s.rate), null) as suspended_rates
            from merchants m
            left join merchant_tickets t on t.merchant_id = m.id
            left join s on s.merchant_id = m.id
            group by m.id, t.ticket_balance
            order by count(s.id) desc, coalesce(t.ticket_balance, 0) asc, m.name
            """
        )

    def suspended(self, merchant_id):
        return fetch_all(
            """
            select 'scan' as kind, id, customer_name, amount, rate, cashback, suspended_at, created_at
              from scans where merchant_id = %s and status = 'suspended_no_tickets'
            union all
            select 'order', id, customer_name, subtotal, rate, cashback, suspended_at, created_at
              from orders where merchant_id = %s and billing_status = 'suspended_no_tickets'
            order by suspended_at, created_at, id
            """,
            [merchant_id, merchant_id],
        )
