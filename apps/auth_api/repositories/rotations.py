"""Rotations récentes des refresh : ce qu'il faut pour rejouer une réponse perdue."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from apps.common.sql import Row, execute, fetch_one, require_transaction


class RotationRepository(Protocol):
    def lock(self, jti: str) -> Row | None: ...
    def record(self, token_id: int, old_jti: str, new_jti: str, access_jti: str, user_id: UUID, now: datetime,
               keep: timedelta) -> None: ...
    def find(self, old_jti: str) -> Row | None: ...


class PostgresRotationRepository:
    def lock(self, jti):
        require_transaction()
        row = fetch_one("select id from token_blacklist_outstandingtoken where jti = %s for update", [jti])
        if row is None:
            return None
        # Lu APRÈS l'obtention du verrou (autre requête) : voit la rotation qu'on vient d'attendre.
        used = fetch_one("select 1 from token_blacklist_blacklistedtoken where token_id = %s", [row["id"]])
        return {**row, "blacklisted": used is not None}

    def record(self, token_id, old_jti, new_jti, access_jti, user_id, now, keep):
        require_transaction()
        execute("insert into token_blacklist_blacklistedtoken (token_id, blacklisted_at) values (%s, %s)", [token_id, now])
        # Ménage au passage : la table ne garde que les rotations encore rejouables.
        execute("delete from refresh_rotations where user_id = %s and rotated_at < %s", [user_id, now - keep])
        execute(
            "insert into refresh_rotations (old_jti, new_jti, access_jti, user_id, rotated_at) values (%s, %s, %s, %s, %s)",
            [old_jti, new_jti, access_jti, user_id, now],
        )

    def find(self, old_jti):
        return fetch_one(
            """
            select r.access_jti, r.rotated_at, o.token,
                   exists(select 1 from token_blacklist_blacklistedtoken b where b.token_id = o.id) as blacklisted
            from refresh_rotations r join token_blacklist_outstandingtoken o on o.jti = r.new_jti
            where r.old_jti = %s
            """,
            [old_jti],
        )
