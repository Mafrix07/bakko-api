"""Données et clients de test : deux boutiques, des clients, un gérant, un membre de l'équipe."""

from __future__ import annotations

import itertools
import uuid
from datetime import datetime

import pytest
from django.conf import settings as dj_settings
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.auth_api.models import Profile, User
from apps.catalog.models import Category, Merchant, MerchantStaff, Product
from apps.ops.models import AdminGrant
from apps.tickets.models import MerchantTickets

FORBIDDEN = {"cashback_gross", "platform_fee", "tickets_deducted"}
_member_no = itertools.count(1)


# Limites de production (.env.example) : les tests ne dépendent pas d'un .env local aux limites relevées.
STRICT_THROTTLE_RATES = {
    "otp_request_ip": "10/hour",
    "otp_request_phone": "5/hour",
    "otp_verify": "20/hour",
    "refresh_user": "30/hour",
    "refresh_ip": "300/hour",
    "scan_submit": "30/hour",
    "payout_request": "10/hour",
}


@pytest.fixture(autouse=True)
def _isolation(settings, monkeypatch):
    cache.clear()  # compteurs anti-abus remis à zéro
    # DRF lit ce dictionnaire à l'import : on le corrige en place, le temps du test.
    from rest_framework.throttling import SimpleRateThrottle
    for scope, rate in STRICT_THROTTLE_RATES.items():
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, scope, rate)
    settings.BAKKO_SMS_GATEWAY = "disabled"
    settings.BAKKO_QR_SIGNING_KEY = "cle-de-test-pour-les-qr-" * 3
    settings.JWT_REFRESH_GRACE_SECONDS = 20
    settings.BAKKO_ALLOW_TEST_OTP = True
    settings.BAKKO_TEST_OTP = {"22890000002": "123456", "22890000005": "654321"}


@pytest.fixture
def shops(db):
    cat = Category.objects.create(id="food", label="Restos", icon="Utensils", tint="#fff", accent="#000")
    tonton = Merchant.objects.create(id="tonton", name="Chez Tonton", category=cat, quarter="Tokoin", rate=10, code="2048",
                                     orderable=True, delivery_fee=500)
    fresh = Merchant.objects.create(id="fresh", name="Fresh Cut", category=cat, quarter="Bè", rate=6, code="3001")
    Product.objects.create(id="shawarma", merchant=tonton, name="Shawarma", price=2500)
    MerchantTickets.objects.create(merchant=tonton, ticket_balance=0)
    return {"tonton": tonton, "fresh": fresh}


def make_user(phone: str, first_name: str | None = "Ama") -> User:
    user = User.objects.create_user(phone)
    if first_name:
        n = next(_member_no)
        Profile.objects.create(user=user, first_name=first_name, neighborhood="Bè", member_no=n, referral_code=f"BAK-TST{n}")
    return user


def client_for(user: User) -> APIClient:
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return api


@pytest.fixture
def ama(shops):
    return make_user("22890000002", "Ama")


@pytest.fixture
def kofi(shops):
    return make_user("22890000004", "Kofi")


@pytest.fixture
def merchant_user(shops):
    user = make_user("22890000001", None)
    MerchantStaff.objects.create(merchant=shops["tonton"], phone=user.phone)
    return user


@pytest.fixture
def admin_user(shops):
    user = make_user("22890000009", None)
    AdminGrant.objects.create(user=user, note="test")
    return user


def m(path: str) -> str:
    return f"/api/v1/{dj_settings.BAKKO_MERCHANT_PREFIX}/{path}"


def a(path: str) -> str:
    return f"/api/v1/{dj_settings.BAKKO_ADMIN_PREFIX}/{path}"


def scan_payload(amount: int, code: str = "2048", **extra) -> dict:
    return {"code": code, "amount": amount, "client_uuid": str(uuid.uuid4()), **extra}


def iso(dt: datetime) -> str:
    return dt.isoformat()


def keys_deep(value) -> set[str]:
    """Toutes les clés d'une réponse JSON, à toute profondeur."""
    if isinstance(value, dict):
        return set(value) | set().union(*(keys_deep(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(keys_deep(v) for v in value)) if value else set()
    return set()
