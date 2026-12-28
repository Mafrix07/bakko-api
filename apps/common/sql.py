"""
Accès SQL paramétré (django.db.connection.cursor). Jamais de concaténation de valeurs :
les paramètres passent toujours par %s.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.db import connection, transaction

Row = dict[str, Any]


def fetch_all(sql: str, params: Sequence[Any] | None = None) -> list[Row]:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        if cur.description is None:
            return []
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def fetch_one(sql: str, params: Sequence[Any] | None = None) -> Row | None:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def fetch_value(sql: str, params: Sequence[Any] | None = None) -> Any:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        row = cur.fetchone()
        return row[0] if row else None


def execute(sql: str, params: Sequence[Any] | None = None) -> int:
    with connection.cursor() as cur:
        cur.execute(sql, params or [])
        return cur.rowcount


def require_transaction() -> None:
    """Les verrous FOR UPDATE n'ont de sens que dans une transaction."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Cette opération doit tourner dans transaction.atomic().")
