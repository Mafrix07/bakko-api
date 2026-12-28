from django.urls import path

from .views import CatalogView, FavoritesView, FavoriteView, MerchantProductToggleView, MerchantQrView, MerchantShopView

client_patterns = [
    path("catalog", CatalogView.as_view()),
    path("favorites", FavoritesView.as_view()),
    path("favorites/<slug:merchant_id>", FavoriteView.as_view()),
]

merchant_patterns = [
    path("shop", MerchantShopView.as_view()),
    path("shop/qr", MerchantQrView.as_view()),
    path("products/<slug:product_id>/toggle", MerchantProductToggleView.as_view()),
]
