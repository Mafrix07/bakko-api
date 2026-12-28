"""Commandes : SQL paramétré (numéro tiré d'une séquence, verrous explicites)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from apps.common.sql import Row, execute, fetch_all, fetch_one, fetch_value, require_transaction

ORDER_COLUMNS = (
    "id, number, merchant_id, user_id, customer_name, customer_phone, lines, subtotal, delivery_fee, total, cashback,"
    " rate, mode, payment, address, delivery_lat, delivery_lng, delivery_landmark, delivery_accuracy_m, status, billing_status, cashback_gross, platform_fee, tickets_deducted,"
    " suspended_at, created_at, updated_at"
)


def _decoded(row: Row | None) -> Row | None:
    """Le curseur brut rend le jsonb en texte (Django le décode dans l'ORM, pas ici)."""
    if row is not None and isinstance(row.get("lines"), str):
        row["lines"] = json.loads(row["lines"])
    return row


class OrderRepository(Protocol):
    def insert(self, **fields: Any) -> Row: ...
    def merchant_of(self, order_id: UUID) -> str | None: ...
    def lock(self, order_id: UUID) -> Row | None: ...
    def get(self, order_id: UUID) -> Row: ...
    def set_status(self, order_id: UUID, status: str) -> Row: ...
    def for_user(self, user_id: UUID, limit: int = 60) -> list[Row]: ...
    def for_merchant(self, merchant_id: str, limit: int = 80) -> list[Row]: ...
    def purge_locations(self, closed_before: datetime) -> int: ...


class PostgresOrderRepository:
    def insert(self, **f):
        require_transaction()
        row = fetch_one(
            f"""
            insert into orders (id, number, merchant_id, user_id, customer_name, customer_phone, lines, subtotal,
                delivery_fee, total, cashback, rate, mode, payment, address, delivery_lat, delivery_lng, delivery_landmark,
                delivery_accuracy_m, status, billing_status, cashback_gross, platform_fee, tickets_deducted, created_at, updated_at)
            values (gen_random_uuid(), nextval('order_number_seq'), %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, 'sent', 'pending', 0, 0, 0, now(), now())
            returning {ORDER_COLUMNS}
            """,
            [f["merchant_id"], f["user_id"], f["customer_name"], f["customer_phone"], json.dumps(f["lines"]),
             f["subtotal"], f["delivery_fee"], f["total"], f["cashback"], f["rate"], f["mode"], f["payment"], f["address"],
             f.get("delivery_lat"), f.get("delivery_lng"), f.get("delivery_landmark"), f.get("delivery_accuracy_m")],
        )
        assert row is not None
        return _decoded(row)

    def merchant_of(self, order_id):
        return fetch_value("select merchant_id from orders where id = %s", [order_id])

    def lock(self, order_id):
        require_transaction()
        return _decoded(fetch_one(f"select {ORDER_COLUMNS} from orders where id = %s for update", [order_id]))

    def get(self, order_id):
        row = _decoded(fetch_one(f"select {ORDER_COLUMNS} from orders where id = %s", [order_id]))
        assert row is not None
        return row

    def set_status(self, order_id, status):
        execute("update orders set status = %s, updated_at = now() where id = %s", [status, order_id])
        return self.get(order_id)

    def for_user(self, user_id, limit=60):
        rows = fetch_all(f"select {ORDER_COLUMNS} from orders where user_id = %s order by created_at desc limit %s", [user_id, limit])
        return [_decoded(r) for r in rows]

    def for_merchant(self, merchant_id, limit=80):
        rows = fetch_all(
            f"select {ORDER_COLUMNS} from orders where merchant_id = %s order by created_at desc limit %s",
            [merchant_id, max(1, min(limit, 500))],
        )
        return [_decoded(r) for r in rows]

    def purge_locations(self, closed_before):
        """
        Loi n°2019-014 : position, précision et repère effacés des commandes remises ou annulées
        avant `closed_before`. La ligne (comptabilité de la boutique) reste ; updated_at n'est pas
        touché, pour que la purge reste idempotente et ne déplace pas la commande dans les listes.
        """
        return execute(
            """
            update orders set delivery_lat = null, delivery_lng = null, delivery_accuracy_m = null, delivery_landmark = null
            where status in ('done', 'cancelled') and updated_at < %s
              and (delivery_lat is not null or delivery_lng is not null
                   or delivery_accuracy_m is not null or delivery_landmark is not null)
            """,
            [closed_before],
        )
