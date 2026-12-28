from __future__ import annotations

from uuid import UUID

from django.db import transaction

from apps.common.errors import DomainError, HiddenResourceError

from ..repositories.catalog import CatalogRepository


class CatalogOperations:
    def __init__(self, catalog: CatalogRepository) -> None:
        self._catalog = catalog

    def snapshot(self) -> dict:
        return self._catalog.snapshot()

    def favorites(self, user_id: UUID) -> list[str]:
        return self._catalog.favorites(user_id)

    def set_favorite(self, user_id: UUID, merchant_id: str, on: bool) -> None:
        if not self._catalog.set_favorite(user_id, merchant_id, on):
            raise DomainError("unknown_merchant")


class MerchantShopOperations:
    def __init__(self, catalog: CatalogRepository) -> None:
        self._catalog = catalog

    def shop(self, merchant_id: str):
        shop = self._catalog.shop(merchant_id)
        if shop is None:
            raise HiddenResourceError()
        return shop

    @transaction.atomic
    def toggle_product(self, merchant_id: str, product_id: str):
        product = self._catalog.toggle_product(merchant_id, product_id)
        if product is None:
            raise HiddenResourceError()  # produit d'une autre boutique : introuvable
        return product
