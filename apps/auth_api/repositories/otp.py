from __future__ import annotations

from datetime import datetime
from typing import Protocol

from apps.common.sql import Row, execute, fetch_one, require_transaction


class OtpRepository(Protocol):
    def replace(self, phone: str, code_hash: str, expires_at: datetime) -> None: ...
    def count_attempt(self, phone: str) -> Row | None: ...
    def consume(self, phone: str, code_hash: str) -> bool: ...
    def delete(self, phone: str) -> None: ...
    def purge_expired(self, now: datetime) -> int: ...


class PostgresOtpRepository:
    def replace(self, phone, code_hash, expires_at):
        """Un seul code actif par numéro : le nouveau remplace l'ancien."""
        execute(
            "insert into otp_challenges (phone, code_hash, attempts, expires_at, created_at) values (%s, %s, 0, %s, now())"
            " on conflict (phone) do update set code_hash = excluded.code_hash, attempts = 0,"
            " expires_at = excluded.expires_at, created_at = now()",
            [phone, code_hash, expires_at],
        )

    def count_attempt(self, phone):
        """Incrément atomique (validé tout de suite) ; renvoie l'état du code."""
        return fetch_one(
            "update otp_challenges set attempts = attempts + 1 where phone = %s returning code_hash, attempts, expires_at",
            [phone],
        )

    def consume(self, phone, code_hash):
        require_transaction()
        return fetch_one(
            "delete from otp_challenges where phone = %s and code_hash = %s returning phone", [phone, code_hash]
        ) is not None

    def delete(self, phone):
        execute("delete from otp_challenges where phone = %s", [phone])

    def purge_expired(self, now):
        return execute("delete from otp_challenges where expires_at < %s", [now])
