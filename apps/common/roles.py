"""Lecture des rôles, en SQL paramétré (tables privées, jamais exposées)."""

from __future__ import annotations

from uuid import UUID

from .sql import fetch_value


class RoleResolver:
    def has_profile(self, user_id: UUID) -> bool:
        return bool(fetch_value("select exists(select 1 from profiles where user_id = %s)", [user_id]))

    def merchant_of(self, phone: str) -> str | None:
        if not phone:
            return None
        return fetch_value(
            """
            select s.merchant_id from merchant_staff s
            join merchants m on m.id = s.merchant_id and m.active
            where s.phone = %s order by s.merchant_id limit 1
            """,
            [phone],
        )

    def is_admin(self, user_id: UUID) -> bool:
        return bool(fetch_value("select exists(select 1 from admin_grants where user_id = %s)", [user_id]))
