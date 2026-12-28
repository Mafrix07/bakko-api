"""Passerelle de notifications (abstraite) : en base aujourd'hui, push demain."""

from __future__ import annotations

from typing import Literal, Protocol
from uuid import UUID

from .sql import execute

NoticeKind = Literal["gain", "order", "promo", "info"]


class Notifier(Protocol):
    def notify(self, user_id: UUID, kind: NoticeKind, title: str, body: str, link: str | None = None) -> None: ...


class DatabaseNotifier:
    """Écrit dans la table notices, dans la transaction en cours (annulée avec elle)."""

    def notify(self, user_id: UUID, kind: NoticeKind, title: str, body: str, link: str | None = None) -> None:
        execute(
            "insert into notices (id, user_id, kind, title, body, link, read, created_at)"
            " values (gen_random_uuid(), %s, %s, %s, %s, %s, false, now())",
            [user_id, kind, title, body, link],
        )
