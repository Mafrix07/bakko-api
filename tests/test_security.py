"""Accès fail-closed, URLs neutres, en-têtes, CORS, OTP et limites anti-abus."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.auth_api.models import RefreshRotation

from .conftest import a, client_for, m

NEUTRAL = {"detail": "Not found."}


@pytest.mark.django_db
def test_unknown_url_and_obvious_urls_are_plain_404():
    api = APIClient()
    for url in ("/admin/", "/api/v1/admin/payouts", "/api/v1/pro/scans", "/api/admin", "/api/v1/nope"):
        r = api.get(url)
        assert r.status_code == 404 and r.json() == NEUTRAL, url


@pytest.mark.django_db
def test_reserved_routes_look_inexistent_without_the_role(ama, merchant_user, admin_user):
    anonymous, client, shop, team = APIClient(), client_for(ama), client_for(merchant_user), client_for(admin_user)
    for api in (anonymous, client):
        for url in (m("scans"), m("tickets"), a("session"), a("payouts")):
            r = api.get(url)
            assert r.status_code == 404 and r.json() == NEUTRAL, url
        # Même un POST sur une route qui n'accepte que POST : 404, pas 405 ni 401.
        assert api.post(m("tickets"), {}, format="json").status_code == 404
    assert shop.get(a("session")).status_code == 404  # commerçant ≠ équipe
    assert shop.get(m("scans")).status_code == 200
    assert team.get(a("session")).json() == {"ok": True}
    assert team.get(m("scans")).status_code == 404  # équipe ≠ boutique


@pytest.mark.django_db
def test_invalid_token_on_reserved_route_is_404():
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION="Bearer abc.def.ghi")
    assert api.get(a("merchants")).status_code == 404


@pytest.mark.django_db
def test_merchant_cannot_touch_another_shop_scan(shops, ama, merchant_user):
    from apps.catalog.models import MerchantStaff

    from .conftest import make_user, scan_payload

    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, code="3001"), format="json")  # Fresh Cut
    other = make_user("22890000007", None)
    MerchantStaff.objects.create(merchant=shops["fresh"], phone=other.phone)
    d = client_for(merchant_user).post(m(f"scans/{r.json()['scan_id']}/decision"), {"accept": True}, format="json")
    assert d.status_code == 404 and d.json() == NEUTRAL


@pytest.mark.django_db
def test_security_headers_and_strict_cors():
    r = APIClient().get("/api/v1/health", HTTP_ORIGIN="https://evil.example")
    assert r["X-Frame-Options"] == "DENY"
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["Referrer-Policy"] == "no-referrer"
    assert "Access-Control-Allow-Origin" not in r
    ok = APIClient().get("/api/v1/health", HTTP_ORIGIN="http://localhost:5180")
    assert ok["Access-Control-Allow-Origin"] == "http://localhost:5180"
    # Vite ouvert par 127.0.0.1 : autre origine, elle aussi autorisée en local.
    ip = APIClient().get("/api/v1/health", HTTP_ORIGIN="http://127.0.0.1:5180")
    assert ip["Access-Control-Allow-Origin"] == "http://127.0.0.1:5180"
    # Pré-vol du navigateur avant un POST JSON avec jeton.
    pre = APIClient().options(
        "/api/v1/scans", HTTP_ORIGIN="http://127.0.0.1:5180",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST", HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type",
    )
    assert pre["Access-Control-Allow-Origin"] == "http://127.0.0.1:5180"
    assert "authorization" in pre["Access-Control-Allow-Headers"].lower()


@pytest.mark.django_db
def test_otp_login_and_refresh_rotation(shops):
    api = APIClient()
    assert api.post("/api/v1/auth/otp/request", {"phone": "90 00 00 02"}, format="json").status_code == 202
    r = api.post("/api/v1/auth/otp/verify", {"phone": "+22890000002", "code": "123456"}, format="json")
    assert r.status_code == 200, r.content
    tokens = r.json()
    assert tokens["has_profile"] is False
    # Le code est à usage unique.
    assert api.post("/api/v1/auth/otp/verify", {"phone": "90000002", "code": "123456"}, format="json").status_code == 400
    # Rotation : le refresh utilisé une fois est mis en liste noire.
    rotated = api.post("/api/v1/auth/refresh", {"refresh": tokens["refresh"]}, format="json")
    assert rotated.status_code == 200 and rotated.json()["refresh"] != tokens["refresh"]
    # Passé le délai de grâce (tests/test_refresh.py), l'ancien est refusé.
    RefreshRotation.objects.update(rotated_at=timezone.now() - timedelta(seconds=21))
    assert api.post("/api/v1/auth/refresh", {"refresh": tokens["refresh"]}, format="json").status_code == 401


@pytest.mark.django_db
def test_otp_bruteforce_is_capped(shops):
    api = APIClient()
    api.post("/api/v1/auth/otp/request", {"phone": "90000005"}, format="json")
    for _ in range(5):
        assert api.post("/api/v1/auth/otp/verify", {"phone": "90000005", "code": "000000"}, format="json").json() == {"error": "otp_invalid"}
    # 6e essai, même avec le bon code : refusé, le code est détruit.
    assert api.post("/api/v1/auth/otp/verify", {"phone": "90000005", "code": "654321"}, format="json").status_code == 400


@pytest.mark.django_db
def test_otp_request_is_throttled_per_phone(shops):
    api = APIClient()
    codes = [api.post("/api/v1/auth/otp/request", {"phone": "90000002"}, format="json").status_code for _ in range(6)]
    assert codes[:5] == [202] * 5 and codes[5] == 429


@pytest.mark.django_db
def test_scan_submission_is_throttled(ama, settings):
    from apps.common.throttles import ScanSubmitThrottle

    ScanSubmitThrottle.THROTTLE_RATES = {**ScanSubmitThrottle.THROTTLE_RATES, "scan_submit": "2/hour"}
    try:
        api = client_for(ama)
        from .conftest import scan_payload

        codes = [api.post("/api/v1/scans", scan_payload(1000), format="json").status_code for _ in range(3)]
        assert codes == [201, 201, 429]
    finally:
        ScanSubmitThrottle.THROTTLE_RATES = {**ScanSubmitThrottle.THROTTLE_RATES, "scan_submit": "30/hour"}
