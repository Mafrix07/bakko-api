"""Compte du client : profil, parrainage, export et suppression (Loi n°2019-014)."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from apps.common.errors import DomainError
from apps.common.money import fmt_f
from apps.common.notifications import Notifier
from apps.common.sql import Row
from apps.wallet.repositories import WalletRepository

from ..repositories.accounts import AccountRepository


@dataclass(frozen=True, slots=True)
class FounderPolicy:
    seats: int = 500
    bonus: int = 500


class AccountOperations:
    def __init__(self, accounts: AccountRepository, wallet: WalletRepository, notifier: Notifier,
                 staff, founders: FounderPolicy) -> None:
        self._accounts = accounts
        self._wallet = wallet
        self._notifier = notifier
        self._staff = staff
        self._founders = founders

    def me(self, user_id: UUID, phone: str) -> dict:
        profile = self._accounts.profile(user_id)
        return {
            "phone": phone,
            "profile": profile,
            "referrals": self._accounts.referrals(user_id) if profile else None,
            # La boutique gérée (null sinon). Le rôle équipe n'est jamais annoncé ici.
            "merchant_id": self._staff.merchant_of(phone),
        }

    @transaction.atomic
    def complete_profile(self, user_id: UUID, first_name: str, neighborhood: str, referral: str | None) -> Row:
        name = first_name.strip()
        if not 2 <= len(name) <= 30:
            raise DomainError("invalid_name")
        if not self._accounts.neighborhood_exists(neighborhood):
            raise DomainError("invalid_neighborhood")
        if self._accounts.profile(user_id) is not None:
            return self._accounts.update_profile(user_id, name, neighborhood)

        referrer = self._accounts.referrer_id(referral.strip().upper()) if referral else None
        # Les N premiers inscrits sont Membres Fondateurs (verrou : pas de dépassement).
        founder = self._accounts.lock_founder_seats() < self._founders.seats
        profile = self._accounts.create_profile(user_id, name, neighborhood, referrer, founder)
        if founder:
            self._wallet.insert(
                user_id=user_id, kind="bonus", amount=self._founders.bonus, value=self._founders.bonus, status="pending",
                label="Bonus Membre Fondateur", detail="Débloqué à ton premier achat validé",
            )
        self._notifier.notify(
            user_id, "info", f"Bienvenue chez Bakko, {name} !",
            f"Tes {fmt_f(self._founders.bonus)} de bienvenue t'attendent : fais ton premier achat chez un partenaire pour les débloquer."
            if founder else "Fais ton premier achat chez un partenaire pour commencer à gagner.",
            "/explorer",
        )
        return profile

    def export(self, user_id: UUID) -> dict:
        return self._accounts.export(user_id)

    @transaction.atomic
    def delete(self, user_id: UUID) -> None:
        # Une demande de forfait / retrait en cours doit d'abord être payée ou refusée.
        if self._accounts.pending_payouts(user_id):
            raise DomainError("pending_payout")
        self._accounts.erase(user_id)
