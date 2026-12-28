"""Scans : SQL paramétré. L'idempotence repose sur l'index unique client_uuid."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from apps.common.pagination import Page, PageRequest
from apps.common.sql import Row, execute, fetch_all, fetch_one, fetch_value, require_transaction

SCAN_COLUMNS = (
    "id, merchant_id, user_id, customer_name, amount, cashback, rate, status, new_customer, cashback_gross,"
    " platform_fee, tickets_deducted, mode, payment_method, client_uuid, scanned_at_device, received_at_server,"
    " created_at, decided_at, suspended_at"
)


class ScanRepository(Protocol):
    def by_client_uuid(self, client_uuid: UUID) -> Row | None: ...
    def insert_if_absent(self, **fields: Any) -> Row | None: ...
    def recent_pending_count(self, user_id: UUID, since: datetime) -> int: ...
    def is_returning_customer(self, user_id: UUID, merchant_id: str) -> bool: ...
    def merchant_of(self, scan_id: UUID) -> str | None: ...
    def lock(self, scan_id: UUID) -> Row: ...
    def get(self, scan_id: UUID) -> Row: ...
    def mark_refused(self, scan_id: UUID, actor: UUID) -> None: ...
    def mark_decided(self, scan_id: UUID, actor: UUID) -> None: ...
    def for_merchant(self, merchant_id: str, since: datetime, page: PageRequest) -> Page: ...


class PostgresScanRepository:
    def by_client_uuid(self, client_uuid):
        return fetch_one(f"select {SCAN_COLUMNS} from scans where client_uuid = %s", [client_uuid])

    def insert_if_absent(self, **f):
        """Renvoie None si ce client_uuid existe déjà (renvoi, ou double envoi simultané)."""
        require_transaction()
        return fetch_one(
            f"""
            insert into scans (id, merchant_id, user_id, customer_name, amount, cashback, rate, status, new_customer,
                cashback_gross, platform_fee, tickets_deducted, mode, payment_method, client_uuid,
                scanned_at_device, received_at_server, created_at)
            values (gen_random_uuid(), %s, %s, %s, %s, %s, %s, 'pending', %s, 0, 0, 0, %s, %s, %s, %s, now(), now())
            on conflict (client_uuid) do nothing
            returning {SCAN_COLUMNS}
            """,
            [f["merchant_id"], f["user_id"], f["customer_name"], f["amount"], f["cashback"], f["rate"],
             f["new_customer"], f["mode"], f["payment_method"], f["client_uuid"], f["scanned_at_device"]],
        )

    def recent_pending_count(self, user_id, since):
        return int(fetch_value(
            "select count(*) from scans where user_id = %s and status = 'pending' and created_at > %s", [user_id, since]
        ))

    def is_returning_customer(self, user_id, merchant_id):
        return bool(fetch_value(
            "select exists(select 1 from scans where user_id = %s and merchant_id = %s and status = 'validated')",
            [user_id, merchant_id],
        ))

    def merchant_of(self, scan_id):
        return fetch_value("select merchant_id from scans where id = %s", [scan_id])

    def lock(self, scan_id):
        require_transaction()
        row = fetch_one(f"select {SCAN_COLUMNS} from scans where id = %s for update", [scan_id])
        assert row is not None
        return row

    def get(self, scan_id):
        row = fetch_one(f"select {SCAN_COLUMNS} from scans where id = %s", [scan_id])
        assert row is not None
        return row

    def mark_refused(self, scan_id, actor):
        execute(
            "update scans set status = 'refused', decided_at = now(), decided_by = %s, suspended_at = null where id = %s",
            [actor, scan_id],
        )

    def mark_decided(self, scan_id, actor):
        execute("update scans set decided_at = now(), decided_by = %s where id = %s", [actor, scan_id])

    def for_merchant(self, merchant_id, since, page):
        """Les achats à valider d'abord (toujours en première page), puis du plus récent au plus ancien."""
        rank = "(case when status = 'pending' then 0 else 1 end)"
        after, params = "", []
        if page.after:
            after = f"and ({rank} > %s or ({rank} = %s and (created_at, id) < (%s, %s)))"
            params = [page.after.rank, page.after.rank, page.after.at, page.after.id]
        rows = fetch_all(
            f"select {SCAN_COLUMNS} from scans where merchant_id = %s"
            f" and (created_at >= %s or status = 'suspended_no_tickets') {after}"
            f" order by {rank}, created_at desc, id desc limit %s",
            [merchant_id, since, *params, page.limit + 1],
        )
        return Page.build(rows, page, rank=lambda row: 0 if row["status"] == "pending" else 1)
