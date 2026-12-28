"""Catalogue public et favoris (ORM : pas d'argent en jeu)."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from django.db import IntegrityError, transaction

from ..models import Category, Favorite, Merchant, Neighborhood, Product


class CatalogRepository(Protocol):
    def snapshot(self) -> dict: ...
    def favorites(self, user_id: UUID) -> list[str]: ...
    def set_favorite(self, user_id: UUID, merchant_id: str, on: bool) -> bool: ...
    def shop(self, merchant_id: str) -> Merchant | None: ...
    def toggle_product(self, merchant_id: str, product_id: str) -> Product | None: ...


class OrmCatalogRepository:
    def snapshot(self) -> dict:
        merchants = list(Merchant.objects.filter(active=True).order_by("created_at"))
        ids = [m.id for m in merchants]
        return {
            "categories": list(Category.objects.order_by("sort")),
            "neighborhoods": list(Neighborhood.objects.order_by("sort")),
            "merchants": merchants,
            "products": list(Product.objects.filter(merchant_id__in=ids).order_by("sort")),
        }

    def favorites(self, user_id: UUID) -> list[str]:
        return list(Favorite.objects.filter(user_id=user_id).order_by("-created_at").values_list("merchant_id", flat=True))

    def set_favorite(self, user_id: UUID, merchant_id: str, on: bool) -> bool:
        if not on:
            Favorite.objects.filter(user_id=user_id, merchant_id=merchant_id).delete()
            return True
        if not Merchant.objects.filter(id=merchant_id, active=True).exists():
            return False
        try:
            with transaction.atomic():
                Favorite.objects.get_or_create(user_id=user_id, merchant_id=merchant_id)
        except IntegrityError:
            pass
        return True

    def shop(self, merchant_id: str) -> Merchant | None:
        return Merchant.objects.filter(id=merchant_id).first()

    def toggle_product(self, merchant_id: str, product_id: str) -> Product | None:
        product = Product.objects.select_for_update().filter(id=product_id, merchant_id=merchant_id).first()
        if product is None:
            return None
        product.available = not product.available
        product.save(update_fields=["available"])
        return product
