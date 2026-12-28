"""Lecture du catalogue (ORM : données publiques, non financières)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from django.db.models import Q

from ..models import Merchant, Product


@dataclass(frozen=True, slots=True)
class MerchantInfo:
    id: str
    name: str
    rate: int
    boost_rate: int | None
    orderable: bool
    delivery_fee: int | None
    code: str

    @property
    def effective_rate(self) -> int:
        return self.boost_rate or self.rate


@dataclass(frozen=True, slots=True)
class ProductInfo:
    id: str
    name: str
    icon: str
    price: int
    available: bool


class MerchantDirectory(Protocol):
    def find_active(self, code_or_id: str) -> MerchantInfo | None: ...
    def get_active(self, merchant_id: str) -> MerchantInfo | None: ...
    def products(self, merchant_id: str, ids: list[str]) -> dict[str, ProductInfo]: ...


def _info(m: Merchant) -> MerchantInfo:
    return MerchantInfo(m.id, m.name, m.rate, m.boost_rate, m.orderable, m.delivery_fee, m.code)


class OrmMerchantDirectory:
    def find_active(self, code_or_id: str) -> MerchantInfo | None:
        m = Merchant.objects.filter(Q(code=code_or_id) | Q(id=code_or_id), active=True).first()
        return _info(m) if m else None

    def get_active(self, merchant_id: str) -> MerchantInfo | None:
        m = Merchant.objects.filter(id=merchant_id, active=True).first()
        return _info(m) if m else None

    def products(self, merchant_id: str, ids: list[str]) -> dict[str, ProductInfo]:
        rows = Product.objects.filter(merchant_id=merchant_id, id__in=ids).only("id", "name", "icon", "price", "available")
        return {p.id: ProductInfo(p.id, p.name, p.icon, p.price, p.available) for p in rows}
