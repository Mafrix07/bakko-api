"""
Racine de composition : le seul endroit qui assemble les implémentations concrètes.
Chaque service reçoit ses dépendances par son constructeur ; les tests construisent
les mêmes services avec des doublures (fakes) à la place.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.core.cache import cache

from apps.auth_api.gateways import build_sms_gateway
from apps.auth_api.repositories import PostgresAccountRepository, PostgresOtpRepository, PostgresRotationRepository
from apps.auth_api.services.account import AccountOperations, FounderPolicy
from apps.auth_api.services.otp import OtpPolicy, OtpService
from apps.auth_api.services.rotation import RefreshRotator
from apps.auth_api.services.sms_quota import SmsDailyQuota
from apps.auth_api.services.tokens import SimpleJwtIssuer
from apps.catalog.repositories import OrmCatalogRepository, OrmMerchantDirectory
from apps.catalog.services.catalog import CatalogOperations, MerchantShopOperations
from apps.catalog.services.qr import MerchantQrOperations, QrSigner
from apps.common.clock import SystemClock
from apps.common.notifications import DatabaseNotifier
from apps.common.roles import RoleResolver
from apps.ops.repositories import PostgresAdminRepository
from apps.ops.services.operations import AdminOperations
from apps.orders.repositories import PostgresOrderRepository
from apps.orders.services.operations import ClientOrderOperations, MerchantOrderOperations
from apps.payouts.services.operations import ClientPayoutOperations
from apps.payouts.services.strategies import default_registry
from apps.scans.repositories import PostgresScanRepository
from apps.scans.services.client import ClientScanOperations
from apps.scans.services.merchant import MerchantScanOperations
from apps.scans.services.rules import ScanRules
from apps.tickets.repositories import PostgresTicketLedger, PostgresTicketOrderRepository
from apps.tickets.services.billing import Tariff
from apps.tickets.services.merchant import MerchantTicketOperations
from apps.tickets.services.settlement import TicketSettlement
from apps.wallet.repositories import PostgresNoticeRepository, PostgresWalletRepository
from apps.wallet.services import ClientWalletOperations, WalletGains

# -- briques ----------------------------------------------------------------


def role_resolver() -> RoleResolver:
    return RoleResolver()


def wallet_repository() -> PostgresWalletRepository:
    return PostgresWalletRepository()


def ticket_settlement() -> TicketSettlement:
    return TicketSettlement(
        ledger=PostgresTicketLedger(),
        gains=WalletGains(PostgresWalletRepository(), DatabaseNotifier()),
        tariff=Tariff.from_settings(),
    )


# -- services par responsabilité --------------------------------------------


def otp_service() -> OtpService:
    policy = OtpPolicy(
        ttl=timedelta(seconds=settings.BAKKO_OTP_TTL_SECONDS),
        max_attempts=settings.BAKKO_OTP_MAX_ATTEMPTS,
        secret=settings.SECRET_KEY.encode(),
        test_codes=dict(settings.BAKKO_TEST_OTP) if settings.BAKKO_ALLOW_TEST_OTP else {},
    )
    clock = SystemClock()
    quota = SmsDailyQuota(settings.BAKKO_SMS_DAILY_GLOBAL_LIMIT, cache, clock)
    return OtpService(PostgresOtpRepository(), PostgresAccountRepository(), build_sms_gateway(), clock, policy, quota)


def token_issuer() -> SimpleJwtIssuer:
    return SimpleJwtIssuer()


def refresh_rotator() -> RefreshRotator:
    return RefreshRotator(PostgresRotationRepository(), SystemClock(), timedelta(seconds=settings.JWT_REFRESH_GRACE_SECONDS))


def account_operations() -> AccountOperations:
    return AccountOperations(
        PostgresAccountRepository(), PostgresWalletRepository(), DatabaseNotifier(), RoleResolver(),
        FounderPolicy(seats=settings.BAKKO_FOUNDER_SEATS, bonus=settings.BAKKO_FOUNDER_BONUS_XOF),
    )


def catalog_operations() -> CatalogOperations:
    return CatalogOperations(OrmCatalogRepository())


def merchant_shop_operations() -> MerchantShopOperations:
    return MerchantShopOperations(OrmCatalogRepository())


def qr_signer() -> QrSigner:
    return QrSigner(settings.BAKKO_QR_SIGNING_KEY)


def merchant_qr_operations() -> MerchantQrOperations:
    return MerchantQrOperations(qr_signer())


def client_wallet_operations() -> ClientWalletOperations:
    return ClientWalletOperations(PostgresWalletRepository(), PostgresNoticeRepository())


def client_scan_operations() -> ClientScanOperations:
    return ClientScanOperations(
        scans=PostgresScanRepository(), wallet=PostgresWalletRepository(), merchants=OrmMerchantDirectory(),
        profiles=PostgresAccountRepository(), staff=RoleResolver(), clock=SystemClock(), rules=ScanRules.from_settings(),
        qr=qr_signer(),
    )


def merchant_scan_operations() -> MerchantScanOperations:
    return MerchantScanOperations(
        PostgresScanRepository(), PostgresWalletRepository(), ticket_settlement(), DatabaseNotifier(), SystemClock()
    )


def client_order_operations() -> ClientOrderOperations:
    return ClientOrderOperations(
        PostgresOrderRepository(), PostgresWalletRepository(), OrmMerchantDirectory(), PostgresAccountRepository(), DatabaseNotifier()
    )


def merchant_order_operations() -> MerchantOrderOperations:
    return MerchantOrderOperations(PostgresOrderRepository(), PostgresWalletRepository(), ticket_settlement(), DatabaseNotifier())


def merchant_ticket_operations() -> MerchantTicketOperations:
    return MerchantTicketOperations(PostgresTicketLedger(), PostgresTicketOrderRepository(), Tariff.from_settings())


def client_payout_operations() -> ClientPayoutOperations:
    return ClientPayoutOperations(PostgresWalletRepository(), default_registry(), DatabaseNotifier())


def admin_operations() -> AdminOperations:
    return AdminOperations(
        PostgresAdminRepository(), PostgresTicketOrderRepository(), ticket_settlement(), DatabaseNotifier(), Tariff.from_settings()
    )
