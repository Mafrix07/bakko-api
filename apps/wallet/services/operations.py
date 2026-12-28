"""Lecture du portefeuille et des notifications du client connecté."""

from __future__ import annotations

from uuid import UUID

from django.db import transaction

from apps.common.pagination import PageRequest

from ..repositories.ledger import NoticeRepository, WalletRepository


class ClientWalletOperations:
    def __init__(self, wallet: WalletRepository, notices: NoticeRepository) -> None:
        self._wallet = wallet
        self._notices = notices

    def overview(self, user_id: UUID, page: PageRequest) -> dict:
        history = self._wallet.history(user_id, page)
        # Totaux calculés sur TOUT le grand livre, pas sur la page.
        return {"balance": self._wallet.balance(user_id), "pending_gains": self._wallet.pending_gains(user_id),
                "entries": history.rows, "next_cursor": history.next_cursor}

    @transaction.atomic
    def mark_celebrated(self, user_id: UUID, ids: list[UUID]) -> None:
        self._wallet.mark_celebrated(user_id, ids)

    def notices(self, user_id: UUID) -> list[dict]:
        return self._notices.recent(user_id)

    @transaction.atomic
    def read_all(self, user_id: UUID) -> None:
        self._notices.read_all(user_id)
