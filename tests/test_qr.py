"""QR signés (HMAC-SHA256), chevalets déjà imprimés toujours acceptés, URL signée réservée."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re

import pytest
from rest_framework.test import APIClient

from apps.catalog.models import Merchant
from apps.catalog.services.qr import QrSigner
from apps.scans.models import Scan

from .conftest import a, client_for, m, scan_payload

URL = re.compile(r"^bakko://scan\?m=([a-z0-9_-]+)&c=(\d{4})&s=([A-Za-z0-9_-]{43})$")


def sign(settings, merchant_id: str, code: str) -> str:
    return QrSigner(settings.BAKKO_QR_SIGNING_KEY).sign(merchant_id, code)


def test_signature_is_plain_hmac_sha256():
    expected = hmac.new(b"cle", b"bakko-qr-v1\ntonton\n2048", hashlib.sha256).digest()
    assert QrSigner("cle").sign("tonton", "2048") == base64.urlsafe_b64encode(expected).decode().rstrip("=")
    assert QrSigner("autre").sign("tonton", "2048") != QrSigner("cle").sign("tonton", "2048")


@pytest.mark.django_db
def test_valid_signature_is_accepted(ama, settings):
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, signature=sign(settings, "tonton", "2048")), format="json")
    assert r.status_code == 201 and r.json()["merchant_id"] == "tonton"


@pytest.mark.django_db
def test_invalid_signatures_are_refused(ama, settings):
    good = sign(settings, "tonton", "2048")
    bad = [
        ("A" if good[0] != "A" else "B") + good[1:],  # un caractère changé
        good[:-1],
        "",
        "é" * 43,
        sign(settings, "fresh", "3001"),  # signature d'une autre boutique
        sign(settings, "fresh", "2048"),
        QrSigner("une-autre-cle").sign("tonton", "2048"),
    ]
    for signature in bad:
        r = client_for(ama).post("/api/v1/scans", scan_payload(1000, signature=signature), format="json")
        assert r.status_code == 400, signature
    assert not Scan.objects.exists()
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, signature=bad[0]), format="json")
    assert r.json() == {"error": "invalid_qr"}


@pytest.mark.django_db
def test_signed_qr_dies_when_its_code_goes_to_another_shop(ama, shops, settings):
    old = sign(settings, "tonton", "2048")
    Merchant.objects.filter(id="tonton").update(code="9998")
    Merchant.objects.filter(id="fresh").update(code="2048")
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, signature=old), format="json")
    assert r.json() == {"error": "invalid_qr"}


@pytest.mark.django_db
@pytest.mark.parametrize("extra", [{}, {"signature": None}])
def test_unsigned_stand_still_works(ama, extra):
    assert client_for(ama).post("/api/v1/scans", scan_payload(1000, **extra), format="json").status_code == 201


@pytest.mark.django_db
def test_signed_url_for_the_shop_and_the_team_only(shops, ama, merchant_user, admin_user):
    mine = client_for(merchant_user).get(m("shop/qr"))
    assert mine.status_code == 200
    merchant_id, code, signature = URL.match(mine.json()["url"]).groups()
    assert (merchant_id, code) == ("tonton", "2048")
    # L'URL délivrée passe la vérification du scan.
    assert client_for(ama).post("/api/v1/scans", scan_payload(1000, signature=signature), format="json").status_code == 201
    # Le gérant ne peut pas viser une autre boutique.
    assert client_for(merchant_user).get(m("shop/qr?merchant_id=fresh")).json() == mine.json()

    team = client_for(admin_user)
    assert team.get(a("merchants/tonton/qr")).json() == mine.json()
    assert URL.match(team.get(a("merchants/fresh/qr")).json()["url"])[1] == "fresh"
    assert team.get(a("merchants/inconnue/qr")).status_code == 404
    for api in (APIClient(), client_for(ama)):
        assert api.get(m("shop/qr")).status_code == 404
        assert api.get(a("merchants/tonton/qr")).status_code == 404
    assert client_for(merchant_user).get(a("merchants/tonton/qr")).status_code == 404
