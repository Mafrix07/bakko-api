"""Demandes de recharge de tickets."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from apps.common.sql import Row, fetch_all, fetch_one, fetch_value, require_transaction

TICKET_ORDER_COLUMNS = (
    "id, merchant_id, tickets_count, amount_xof, payment_method, payer_phone, status, created_at, decided_at"
)


class TicketOrderRepository(Protocol):
    def pending_count(self, merchant_id: str) -> int: ...
    def insert(self, merchant_id: str, count: int, amount: int, payment: str, phone: str | None, requested_by: UUID) -> Row: ...
    def for_merchant(self, merchant_id: str, limit: int = 30) -> list[Row]: ...
    def merchant_of(self, order_id: UUID) -> str | None: ...
    def lock(self, order_id: UUID) -> Row: ...
    def decide(self, order_id: UUID, status: str, admin_id: UUID) -> Row: ...
    def listing(self, status: str | None, limit: int) -> list[Row]: ...


class PostgresTicketOrderRepository:
    def pending_count(self, merchant_id):
        return int(fetch_value("select count(*) from ticket_orders where merchant_id = %s and status = 'pending'", [merchant_id]))

    def insert(self, merchant_id, count, amount, payment, phone, requested_by):
        require_transaction()
        row = fetch_one(
            f"insert into ticket_orders (id, merchant_id, tickets_count, amount_xof, payment_method, payer_phone, status,"
            f" requested_by_id, created_at) values (gen_random_uuid(), %s, %s, %s, %s, %s, 'pending', %s, now())"
            f" returning {TICKET_ORDER_COLUMNS}",
            [merchant_id, count, amount, payment, phone, requested_by],
        )
        assert row is not None
        return row

    def for_merchant(self, merchant_id, limit=30):
        return fetch_all(
            f"select {TICKET_ORDER_COLUMNS} from ticket_orders where merchant_id = %s order by created_at desc limit %s",
            [merchant_id, limit],
        )

    def merchant_of(self, order_id):
        return fetch_value("select merchant_id from ticket_orders where id = %s", [order_id])

    def lock(self, order_id):
        require_transaction()
        row = fetch_one(f"select {TICKET_ORDER_COLUMNS} from ticket_orders where id = %s for update", [order_id])
        assert row is not None
        return row

    def decide(self, order_id, status, admin_id):
        row = fetch_one(
            f"update ticket_orders set status = %s, decided_at = now(), decided_by_id = %s where id = %s"
            f" returning {TICKET_ORDER_COLUMNS}",
            [status, admin_id, order_id],
        )
        assert row is not None
        return row

    def listing(self, status, limit):
        return fetch_all(
            f"""
            select t.id, t.merchant_id, m.name as merchant_name, t.tickets_count, t.amount_xof, t.payment_method,
                   t.payer_phone, t.status, t.created_at, t.decided_at,
                   coalesce(b.ticket_balance, 0) as ticket_balance
            from ticket_orders t
            join merchants m on m.id = t.merchant_id
            left join merchant_tickets b on b.merchant_id = t.merchant_id
            where (%s::text is null and t.status = 'pending') or (%s::text = 'history' and t.status <> 'pending')
            order by case when t.status = 'pending' then t.created_at end asc, t.decided_at desc nulls last
            limit %s
            """,
            [status, status, max(1, min(limit, 200))],
        )
