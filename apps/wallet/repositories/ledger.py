"""Grand livre du client : SQL paramétré, montants entiers."""

from __future__ import annotations

from typing import Any, Literal, Protocol
from uuid import UUID

from apps.common.pagination import Page, PageRequest
from apps.common.sql import Row, execute, fetch_all, fetch_one, fetch_value, require_transaction

LEDGER_COLUMNS = (
    "id, user_id, kind, merchant_id, amount, value, status, label, detail, payout_method,"
    " scan_id, order_id, client_uuid, celebrated, created_at, updated_at"
)


class WalletRepository(Protocol):
    def insert(self, **fields: Any) -> Row: ...
    def by_ref(self, kind: Literal["scan", "order"], ref_id: UUID) -> Row | None: ...
    def by_client_uuid(self, client_uuid: UUID) -> Row | None: ...
    def validate_pending(self, entry_id: UUID) -> Row | None: ...
    def unlock_founder_bonus(self, user_id: UUID) -> Row | None: ...
    def refuse_pending_for(self, kind: Literal["scan", "order"], ref_id: UUID, detail: str) -> None: ...
    def set_pending_detail(self, kind: Literal["scan", "order"], ref_id: UUID, detail: str) -> None: ...
    def lock_owner(self, user_id: UUID) -> None: ...
    def balance(self, user_id: UUID) -> int: ...
    def pending_gains(self, user_id: UUID) -> int: ...
    def history(self, user_id: UUID, page: PageRequest) -> Page: ...
    def merchant_name(self, merchant_id: str | None) -> str | None: ...
    def mark_celebrated(self, user_id: UUID, ids: list[UUID]) -> None: ...


class PostgresWalletRepository:
    def insert(self, **fields: Any) -> Row:
        cols = ["user_id", "kind", "merchant_id", "amount", "value", "status", "label", "detail",
                "payout_method", "scan_id", "order_id", "client_uuid"]
        values = [fields.get(c) for c in cols]
        row = fetch_one(
            f"insert into ledger (id, {', '.join(cols)}, celebrated, created_at, updated_at)"
            f" values (gen_random_uuid(), {', '.join(['%s'] * len(cols))}, false, now(), now())"
            f" returning {LEDGER_COLUMNS}",
            values,
        )
        assert row is not None
        return row

    def by_ref(self, kind, ref_id):
        column = "scan_id" if kind == "scan" else "order_id"
        return fetch_one(f"select {LEDGER_COLUMNS} from ledger where {column} = %s", [ref_id])

    def by_client_uuid(self, client_uuid):
        return fetch_one(f"select {LEDGER_COLUMNS} from ledger where client_uuid = %s", [client_uuid])

    def validate_pending(self, entry_id):
        require_transaction()
        return fetch_one(
            f"update ledger set status = 'validated', updated_at = now() where id = %s and status = 'pending'"
            f" returning {LEDGER_COLUMNS}",
            [entry_id],
        )

    def unlock_founder_bonus(self, user_id):
        require_transaction()
        return fetch_one(
            f"update ledger set status = 'validated', updated_at = now() + interval '1 millisecond'"
            f" where user_id = %s and kind = 'bonus' and status = 'pending' returning {LEDGER_COLUMNS}",
            [user_id],
        )

    def refuse_pending_for(self, kind, ref_id, detail):
        column = "scan_id" if kind == "scan" else "order_id"
        execute(
            f"update ledger set status = 'refused', detail = %s, updated_at = now() where {column} = %s and status = 'pending'",
            [detail, ref_id],
        )

    def set_pending_detail(self, kind, ref_id, detail):
        column = "scan_id" if kind == "scan" else "order_id"
        execute(
            f"update ledger set detail = %s, updated_at = now() where {column} = %s and status = 'pending'",
            [detail, ref_id],
        )

    def lock_owner(self, user_id):
        """Sérialise les demandes d'un même client (deux retraits simultanés)."""
        require_transaction()
        execute("select 1 from users where id = %s for update", [user_id])

    def balance(self, user_id):
        return int(
            fetch_value(
                "select coalesce(sum(value) filter (where status = 'validated' or (status = 'pending' and value < 0)), 0)"
                " from ledger where user_id = %s",
                [user_id],
            )
        )

    def pending_gains(self, user_id):
        return int(fetch_value(
            "select coalesce(sum(value), 0) from ledger where user_id = %s and status = 'pending' and value > 0", [user_id]
        ))

    def history(self, user_id, page):
        after = "and (created_at, id) < (%s, %s)" if page.after else ""
        rows = fetch_all(
            f"select {LEDGER_COLUMNS} from ledger where user_id = %s {after} order by created_at desc, id desc limit %s",
            [user_id, *((page.after.at, page.after.id) if page.after else ()), page.limit + 1],
        )
        return Page.build(rows, page)

    def merchant_name(self, merchant_id):
        if not merchant_id:
            return None
        return fetch_value("select name from merchants where id = %s", [merchant_id])

    def mark_celebrated(self, user_id, ids):
        execute("update ledger set celebrated = true where user_id = %s and id = any(%s)", [user_id, ids])


class NoticeRepository(Protocol):
    def recent(self, user_id: UUID, limit: int = 60) -> list[Row]: ...
    def read_all(self, user_id: UUID) -> None: ...


class PostgresNoticeRepository:
    def recent(self, user_id, limit=60):
        return fetch_all(
            "select id, kind, title, body, link, read, created_at from notices where user_id = %s"
            " order by created_at desc limit %s",
            [user_id, limit],
        )

    def read_all(self, user_id):
        execute("update notices set read = true where user_id = %s and not read", [user_id])


