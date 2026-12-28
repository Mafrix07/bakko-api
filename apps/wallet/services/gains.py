"""Crédit des gains : appelé par la facturation, dans la même transaction que le débit."""

from __future__ import annotations

from uuid import UUID

from apps.common.money import fmt_f
from apps.common.notifications import Notifier

from ..repositories.ledger import WalletRepository


class WalletGains:
    def __init__(self, wallet: WalletRepository, notifier: Notifier) -> None:
        self._wallet = wallet
        self._notifier = notifier

    def credit_for(self, kind, ref_id: UUID) -> None:
        entry = self._wallet.by_ref(kind, ref_id)
        if entry is None:
            return  # compte client supprimé : rien à créditer
        validated = self._wallet.validate_pending(entry["id"])
        if validated is None:
            return  # déjà crédité (idempotent)
        name = self._wallet.merchant_name(validated["merchant_id"])
        self._notifier.notify(
            validated["user_id"], "gain", f"+{fmt_f(validated['value'])} sur ton compte",
            f"Ton achat chez {name} est validé." if name else "Ton gain est validé.", "/gains",
        )
        bonus = self._wallet.unlock_founder_bonus(validated["user_id"])
        if bonus is not None:
            self._notifier.notify(
                validated["user_id"], "gain", f"Bonus Fondateur débloqué : +{fmt_f(bonus['value'])}",
                "Merci pour ton premier achat avec Bakko.", "/gains",
            )
