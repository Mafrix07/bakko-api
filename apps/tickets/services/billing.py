"""
Calcul des tickets : logique pure, sans base, en entiers stricts.
Copie exacte de bakko-app/src/services/ticketService.ts (splitOf, planSettlement)
et de la fonction SQL _split de la migration …_tickets_commissions.sql.

Pour un achat de montant M (F CFA) au taux client t (%) :
    part client = floor(M × t / 100)
    coût        = floor(M × (t + points) / 100)          points = 4
    tickets     = max(1, ceil(coût / valeur_ticket))       valeur_ticket = 10 F
    brut        = max(tickets × valeur_ticket, part client)
    commission  = brut − part client
Toujours : brut = part client + commission = tickets × valeur (sauf plancher part client).
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

from django.conf import settings


def _require_int(**values: object) -> None:
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} doit être un int (reçu {type(value).__name__})")


@dataclass(frozen=True, slots=True)
class Tariff:
    ticket_value: int = 10
    platform_points: int = 4
    min_order: int = 100

    def __post_init__(self) -> None:
        _require_int(ticket_value=self.ticket_value, platform_points=self.platform_points, min_order=self.min_order)
        if self.ticket_value <= 0 or self.platform_points < 0 or self.min_order <= 0:
            raise ValueError("tarif invalide")

    @classmethod
    def from_settings(cls) -> "Tariff":
        return cls(settings.BAKKO_TICKET_VALUE_XOF, settings.BAKKO_PLATFORM_POINTS, settings.BAKKO_TICKET_MIN_ORDER)


@dataclass(frozen=True, slots=True)
class Split:
    client: int
    gross: int
    fee: int
    tickets: int


def cashback_of(amount: int, rate: int) -> int:
    """Part du client : floor(M × t / 100)."""
    _require_int(amount=amount, rate=rate)
    return amount * rate // 100


def split_of(amount: int, rate: int, tariff: Tariff = Tariff()) -> Split:
    _require_int(amount=amount, rate=rate)
    if amount <= 0 or rate < 0:
        raise ValueError("montant ou taux invalide")
    client = amount * rate // 100
    cost = amount * (rate + tariff.platform_points) // 100
    tickets = max(1, -(-cost // tariff.ticket_value))  # ceil entier, sans float
    gross = max(tickets * tariff.ticket_value, client)
    return Split(client=client, gross=gross, fee=gross - client, tickets=tickets)


# ---------------------------------------------------------------------------
# Reprise FIFO des achats en attente de tickets
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BillableItem:
    id: Hashable
    tickets: int
    # Ordre de passage : (mise en attente, création, id) — comme ORDER BY dans la base.
    order_key: tuple


@dataclass(frozen=True, slots=True)
class SettlementPlan:
    billed: tuple
    balance: int
    target_waits: bool


def plan_settlement(balance: int, waiting: Sequence[BillableItem], target: BillableItem | None = None) -> SettlementPlan:
    """
    1. Les achats déjà en attente passent du plus ancien au plus récent ; on s'arrête au
       premier qui ne passe pas (jamais un client plus récent avant un plus ancien).
    2. La cible ne passe que si plus personne n'attend devant elle et que le solde suffit.
    Le solde ne descend jamais sous zéro.
    """
    _require_int(balance=balance)
    if balance < 0:
        raise ValueError("solde négatif")
    billed: list = []
    left = balance
    blocked = False
    queue = sorted(waiting, key=lambda item: item.order_key)
    for item in queue:
        if left < item.tickets:
            blocked = True
            break
        left -= item.tickets
        billed.append(item.id)
    if target is None:
        return SettlementPlan(tuple(billed), left, False)
    if any(item.id == target.id for item in queue):
        return SettlementPlan(tuple(billed), left, target.id not in billed)
    if blocked or left < target.tickets:
        return SettlementPlan(tuple(billed), left, True)
    return SettlementPlan((*billed, target.id), left - target.tickets, False)
