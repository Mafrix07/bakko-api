"""
Routes. Aucune adresse évidente : les espaces commerçant et équipe sont montés sous
des préfixes lus dans l'environnement (BAKKO_MERCHANT_PREFIX, BAKKO_ADMIN_PREFIX).
L'admin Django n'est pas installé. Toute adresse inconnue → 404 JSON neutre, le même
corps que pour une route réservée appelée sans le bon rôle.
"""

from django.conf import settings
from django.http import JsonResponse
from django.urls import include, path

from apps.auth_api.urls import client_patterns as auth_routes
from apps.catalog.urls import client_patterns as catalog_routes
from apps.catalog.urls import merchant_patterns as shop_routes
from apps.ops.urls import admin_patterns
from apps.orders.urls import client_patterns as order_routes
from apps.orders.urls import merchant_patterns as merchant_order_routes
from apps.payouts.urls import client_patterns as payout_routes
from apps.scans.urls import client_patterns as scan_routes
from apps.scans.urls import merchant_patterns as merchant_scan_routes
from apps.tickets.urls import merchant_patterns as ticket_routes
from apps.wallet.urls import client_patterns as wallet_routes


def health(request):
    return JsonResponse({"ok": True})


client_routes = auth_routes + catalog_routes + wallet_routes + scan_routes + order_routes + payout_routes
merchant_routes = shop_routes + merchant_scan_routes + merchant_order_routes + ticket_routes

urlpatterns = [
    path("api/v1/health", health),
    path("api/v1/", include(client_routes)),
    path(f"api/v1/{settings.BAKKO_MERCHANT_PREFIX}/", include(merchant_routes)),
    path(f"api/v1/{settings.BAKKO_ADMIN_PREFIX}/", include(admin_patterns)),
]

handler400 = "apps.common.exceptions.bad_request"
handler404 = "apps.common.exceptions.not_found"
handler500 = "apps.common.exceptions.server_error"
