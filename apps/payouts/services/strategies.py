"""
Modes de retrait (Open/Closed) : ajouter un mode = ajouter une stratégie au registre,
sans toucher au service. Clés : data, call, mixx_by_yas, flooz.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar, Literal
from uuid import UUID

from apps.common.errors import DomainError
from apps.common.phone import normalize_togo_phone

LedgerKind = Literal["redeem", "withdraw"]
OPERATORS = {"yas": "Yas", "moov": "Moov Africa"}


@dataclass(frozen=True, slots=True)
class PayoutRequest:
    method: str
    amount: int
    phone: str
    operator: str | None = None
    client_uuid: UUID | None = None


@dataclass(frozen=True, slots=True)
class PayoutPlan:
    """Ce que la stratégie a validé : prêt à écrire dans le grand livre."""

    method: str
    ledger_kind: LedgerKind
    amount: int
    phone: str
    label: str
    detail: str
    notice_title: str
    notice_body: str


class PayoutStrategy(ABC):
    method: ClassVar[str]
    ledger_kind: ClassVar[LedgerKind]

    def plan(self, req: PayoutRequest) -> PayoutPlan:
        phone = normalize_togo_phone(req.phone)
        if phone is None:
            raise DomainError("invalid_phone")
        self.validate(req)
        return self.describe(req, phone)

    @abstractmethod
    def validate(self, req: PayoutRequest) -> None: ...

    @abstractmethod
    def describe(self, req: PayoutRequest, phone: str) -> PayoutPlan: ...


class _BundleStrategy(PayoutStrategy):
    """Forfait opérateur (dès 200 F), montants fixes."""

    ledger_kind = "redeem"
    amounts: ClassVar[frozenset[int]]
    kind_label: ClassVar[str]

    def validate(self, req: PayoutRequest) -> None:
        if req.operator not in OPERATORS:
            raise DomainError("invalid_operator")
        if req.amount not in self.amounts:
            raise DomainError("invalid_amount")

    def describe(self, req: PayoutRequest, phone: str) -> PayoutPlan:
        label = f"Forfait {self.kind_label} {OPERATORS[req.operator or '']}"
        return PayoutPlan(self.method, self.ledger_kind, req.amount, phone, label, f"Pour le {phone[3:]}",
                          "Demande de forfait reçue", f"{label} pour le {phone[3:]}. Tu le reçois très vite.")


class DataBundleStrategy(_BundleStrategy):
    method = "data"
    amounts = frozenset({200, 500, 1000, 2000})
    kind_label = "internet"


class CallBundleStrategy(_BundleStrategy):
    method = "call"
    amounts = frozenset({200, 500, 1000})
    kind_label = "appel"


class _WalletStrategy(PayoutStrategy):
    """Retrait mobile money (dès 10 000 F)."""

    ledger_kind = "withdraw"
    minimum: ClassVar[int] = 10_000
    maximum: ClassVar[int] = 500_000
    wallet_label: ClassVar[str]

    def validate(self, req: PayoutRequest) -> None:
        if req.amount < self.minimum:
            raise DomainError("below_minimum")
        if req.amount > self.maximum:
            raise DomainError("invalid_amount")

    def describe(self, req: PayoutRequest, phone: str) -> PayoutPlan:
        label = f"Retrait {self.wallet_label}"
        return PayoutPlan(self.method, self.ledger_kind, req.amount, phone, label, f"Vers le {phone[3:]}",
                          "Demande de retrait reçue", f"{label} vers le {phone[3:]}.")


class MixxByYasStrategy(_WalletStrategy):
    method = "mixx_by_yas"
    wallet_label = "Mixx by Yas"


class FloozStrategy(_WalletStrategy):
    method = "flooz"
    wallet_label = "Flooz"


class PayoutStrategyRegistry:
    def __init__(self, strategies: list[PayoutStrategy]) -> None:
        self._by_method = {s.method: s for s in strategies}

    def get(self, method: str) -> PayoutStrategy:
        try:
            return self._by_method[method]
        except KeyError:
            raise DomainError("invalid_payout_method") from None

    @property
    def methods(self) -> list[str]:
        return sorted(self._by_method)


def default_registry() -> PayoutStrategyRegistry:
    return PayoutStrategyRegistry([DataBundleStrategy(), CallBundleStrategy(), MixxByYasStrategy(), FloozStrategy()])
