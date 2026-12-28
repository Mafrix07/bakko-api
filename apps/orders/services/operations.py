"""Commandes : le client commande et peut annuler tant qu'elle n'est pas acceptée ;
la boutique la fait avancer, et la remise est facturée en tickets (règle du scan)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Literal
from uuid import UUID

from django.db import transaction

from apps.catalog.repositories import MerchantDirectory
from apps.common.errors import DomainError, HiddenResourceError
from apps.common.notifications import Notifier
from apps.common.sql import Row
from apps.tickets.repositories.ledger import BillableRow
from apps.tickets.services.billing import cashback_of
from apps.tickets.services.settlement import TicketSettlement
from apps.wallet.repositories import WalletRepository

from ..repositories.orders import OrderRepository

NEXT_STATUS = {"sent": "accepted", "accepted": "ready", "ready": "done"}


@dataclass(frozen=True, slots=True)
class OrderRequest:
    merchant_id: str
    items: dict[str, int]
    mode: Literal["pickup", "delivery"]
    payment: Literal["mixx", "flooz", "cash"]
    address: str | None = None
    delivery_lat: float | None = None
    delivery_lng: float | None = None
    delivery_landmark: str | None = None
    delivery_accuracy_m: int | None = None


_MICRO = Decimal("0.000001")  # 6 décimales ≈ 11 cm : bien assez pour un livreur


MAX_ACCURACY_M = 50_000


def _delivery_location(req: OrderRequest) -> tuple[Decimal | None, Decimal | None, str | None, int | None]:
    """Position, repère et précision, gardés pour une livraison seulement (minimisation, Loi n°2019-014)."""
    if req.mode != "delivery":
        return None, None, None, None
    landmark = (req.delivery_landmark or "").strip() or None
    if (req.delivery_lat is None) != (req.delivery_lng is None):
        raise DomainError("invalid_location")
    if req.delivery_lat is None:
        return None, None, landmark, None  # une précision sans position ne veut rien dire
    accuracy = req.delivery_accuracy_m
    if accuracy is not None and not 0 <= accuracy <= MAX_ACCURACY_M:
        raise DomainError("invalid_location")
    lat = Decimal(str(req.delivery_lat)).quantize(_MICRO, ROUND_HALF_EVEN)
    lng = Decimal(str(req.delivery_lng)).quantize(_MICRO, ROUND_HALF_EVEN)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise DomainError("invalid_location")
    return lat, lng, landmark, accuracy


class ClientOrderOperations:
    def __init__(self, orders: OrderRepository, wallet: WalletRepository, merchants: MerchantDirectory,
                 profiles, notifier: Notifier) -> None:
        self._orders = orders
        self._wallet = wallet
        self._merchants = merchants
        self._profiles = profiles
        self._notifier = notifier

    def mine(self, user_id: UUID) -> list[Row]:
        return self._orders.for_user(user_id)

    @transaction.atomic
    def place(self, user_id: UUID, phone: str, req: OrderRequest) -> Row:
        first_name = self._profiles.first_name(user_id)
        if first_name is None:
            raise DomainError("no_profile")
        merchant = self._merchants.get_active(req.merchant_id)
        if merchant is None or not merchant.orderable:
            raise DomainError("not_orderable")
        if req.mode == "delivery" and merchant.delivery_fee is None:
            raise DomainError("no_delivery")
        address = (req.address or "").strip()
        if req.mode == "delivery" and len(address) < 6:
            raise DomainError("invalid_address")
        if not req.items:
            raise DomainError("empty_cart")
        lat, lng, landmark, accuracy = _delivery_location(req)

        products = self._merchants.products(merchant.id, list(req.items))
        lines, subtotal = [], 0
        for product_id, qty in req.items.items():
            product = products.get(product_id)
            if product is None:
                raise DomainError("unknown_product")
            if not product.available:
                raise DomainError("unavailable_product")
            subtotal += product.price * qty
            lines.append({"productId": product.id, "name": product.name, "icon": product.icon, "price": product.price, "qty": qty})

        fee = merchant.delivery_fee if req.mode == "delivery" else 0
        rate = merchant.effective_rate
        order = self._orders.insert(
            merchant_id=merchant.id, user_id=user_id, customer_name=first_name,
            customer_phone=phone if req.mode == "delivery" else None,  # utile au livreur seulement
            lines=lines, subtotal=subtotal, delivery_fee=fee, total=subtotal + fee,
            cashback=cashback_of(subtotal, rate), rate=rate, mode=req.mode, payment=req.payment,
            address=address if req.mode == "delivery" else None,
            delivery_lat=lat, delivery_lng=lng, delivery_landmark=landmark, delivery_accuracy_m=accuracy,
        )
        self._wallet.insert(
            user_id=user_id, kind="order", merchant_id=merchant.id, amount=subtotal, value=order["cashback"],
            status="pending", label=merchant.name, detail="Crédité à la remise de ta commande", order_id=order["id"],
        )
        self._notifier.notify(user_id, "order", f"Commande n°{order['number']} envoyée",
                              f"{merchant.name} a reçu ta commande.", f"/commandes/{order['id']}")
        return order

    @transaction.atomic
    def cancel(self, user_id: UUID, order_id: UUID) -> Row:
        order = self._orders.lock(order_id)
        if order is None or order["user_id"] != user_id:
            raise HiddenResourceError()
        if order["status"] != "sent":
            raise DomainError("too_late_to_cancel")
        self._wallet.refuse_pending_for("order", order_id, "Commande annulée")
        return self._orders.set_status(order_id, "cancelled")


class MerchantOrderOperations:
    def __init__(self, orders: OrderRepository, wallet: WalletRepository, settlement: TicketSettlement,
                 notifier: Notifier) -> None:
        self._orders = orders
        self._wallet = wallet
        self._settlement = settlement
        self._notifier = notifier

    def recent(self, merchant_id: str, limit: int = 80) -> list[Row]:
        return self._orders.for_merchant(merchant_id, limit)

    @transaction.atomic
    def advance(self, merchant_id: str, order_id: UUID) -> Row:
        if self._orders.merchant_of(order_id) != merchant_id:
            raise HiddenResourceError()
        self._settlement.lock(merchant_id)  # 1er verrou : le solde de tickets
        order = self._orders.lock(order_id)
        next_status = NEXT_STATUS.get(order["status"])
        if next_status is None:
            return order
        order = self._orders.set_status(order_id, next_status)
        name = self._wallet.merchant_name(merchant_id)
        number, link, user_id = order["number"], f"/commandes/{order_id}", order["user_id"]

        if next_status == "done":
            target = BillableRow("order", order["id"], merchant_id, order["subtotal"], order["rate"], order["suspended_at"], order["created_at"])
            if not self._settlement.settle(merchant_id, target):
                self._wallet.set_pending_detail("order", order_id, "Commande remise, crédit en cours")
            return self._orders.get(order_id)
        if user_id:
            if next_status == "accepted":
                self._notifier.notify(user_id, "order", f"Commande n°{number} acceptée", f"{name} s'en occupe.", link)
            elif order["mode"] == "delivery":
                self._notifier.notify(user_id, "order", f"Commande n°{number} en route", "Le livreur arrive bientôt.", link)
            else:
                self._notifier.notify(user_id, "order", f"Commande n°{number} prête", f"Passe la récupérer chez {name}.", link)
        return order

    @transaction.atomic
    def cancel(self, merchant_id: str, order_id: UUID) -> Row:
        if self._orders.merchant_of(order_id) != merchant_id:
            raise HiddenResourceError()
        order = self._orders.lock(order_id)
        if order["status"] not in ("sent", "accepted"):
            raise DomainError("too_late_to_cancel")
        self._wallet.refuse_pending_for("order", order_id, "Commande annulée")
        order = self._orders.set_status(order_id, "cancelled")
        if order["user_id"]:
            self._notifier.notify(order["user_id"], "order", f"Commande n°{order['number']} annulée",
                                  "La boutique ne peut pas la préparer pour le moment. Tu ne paies rien.",
                                  f"/commandes/{order_id}")
        return order
