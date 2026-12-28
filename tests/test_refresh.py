"""Renouvellement des jetons : limite par compte, plafond par IP, délai de grâce de 20 s."""

from __future__ import annotations

import threading
from datetime import timedelta

import jwt
import pytest
from django.db import connection
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken

from apps.auth_api.models import RefreshRotation, User

URL = "/api/v1/auth/refresh"


def refresh(token: str, ip: str = "10.0.0.1"):
    return APIClient().post(URL, {"refresh": token}, format="json", REMOTE_ADDR=ip)


def token_for(user: User) -> str:
    return str(RefreshToken.for_user(user))


def age_rotations(seconds: float) -> None:
    for r in RefreshRotation.objects.all():
        RefreshRotation.objects.filter(pk=r.pk).update(rotated_at=r.rotated_at - timedelta(seconds=seconds))


def limit(monkeypatch, **rates: str) -> None:
    for scope, rate in rates.items():
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, scope, rate)


# -- délai de grâce ----------------------------------------------------------


@pytest.mark.django_db
def test_replay_within_grace_returns_the_same_pair(ama):
    old = token_for(ama)
    first = refresh(old)
    assert first.status_code == 200 and first.json()["refresh"] != old
    age_rotations(18)
    again = refresh(old)
    assert again.status_code == 200 and again.json() == first.json()
    # Le couple rendu fonctionne, accès comme refresh.
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {again.json()['access']}")
    assert api.get("/api/v1/me").status_code == 200
    assert refresh(again.json()["refresh"]).status_code == 200


@pytest.mark.django_db
def test_replay_after_grace_is_refused_without_killing_the_session(ama):
    old = token_for(ama)
    current = refresh(old).json()["refresh"]
    age_rotations(21)
    r = refresh(old)
    assert r.status_code == 401 and r.json() == {"error": "not_authenticated"}
    assert refresh(current).status_code == 200


@pytest.mark.django_db
def test_replay_is_refused_once_the_successor_was_used_or_revoked(ama):
    first = token_for(ama)
    second = refresh(first).json()["refresh"]
    assert refresh(second).status_code == 200
    assert refresh(first).status_code == 401  # le successeur a servi : la réponse n'était pas perdue

    old = token_for(ama)
    pair = refresh(old).json()
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {pair['access']}")
    assert api.post("/api/v1/auth/logout", {"refresh": pair["refresh"]}, format="json").status_code == 204
    assert refresh(old).status_code == 401
    assert refresh(pair["refresh"]).status_code == 401


@pytest.mark.django_db
def test_grace_does_not_cover_logout_nor_disabled_or_deleted_accounts(ama, kofi):
    revoked = RefreshToken.for_user(ama)
    revoked.blacklist()
    assert refresh(str(revoked)).status_code == 401

    old = token_for(ama)
    pair = refresh(old).json()
    User.objects.filter(pk=ama.pk).update(is_active=False)
    assert refresh(old).status_code == 401 and refresh(pair["refresh"]).status_code == 401

    old = token_for(kofi)
    pair = refresh(old).json()
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {pair['access']}")
    assert api.delete("/api/v1/me", {"confirm": "SUPPRIMER"}, format="json").status_code == 204
    assert refresh(old).status_code == 401 and refresh(pair["refresh"]).status_code == 401
    assert not RefreshRotation.objects.filter(old_jti=RefreshToken(old, verify=False)["jti"]).exists()


@pytest.mark.django_db
def test_garbage_forged_and_access_tokens_are_refused(ama):
    good = RefreshToken.for_user(ama)
    forged = jwt.encode(good.payload, "x" * 64, algorithm="HS256")
    for bad in ("abc", "a.b.c", forged, str(good.access_token)):
        assert refresh(bad).status_code == 401
    assert APIClient().post(URL, {}, format="json").status_code == 400


@pytest.mark.django_db(transaction=True)
def test_simultaneous_refreshes_give_one_single_pair(ama):
    old, barrier, results = token_for(ama), threading.Barrier(4), []

    def send():
        try:
            barrier.wait(10)
            r = refresh(old)
            results.append((r.status_code, r.json()["refresh"]))
        finally:
            connection.close()

    threads = [threading.Thread(target=send) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert len(results) == 4 and len(set(results)) == 1 and results[0][0] == 200
    assert RefreshRotation.objects.count() == 1


# -- limites -----------------------------------------------------------------


@pytest.mark.django_db
def test_limit_is_per_account_not_per_ip(ama, kofi, monkeypatch):
    limit(monkeypatch, refresh_user="3/hour")
    token = token_for(ama)
    for _ in range(3):
        r = refresh(token)
        assert r.status_code == 200
        token = r.json()["refresh"]
    blocked = refresh(token, ip="10.0.0.99")  # changer d'IP n'y change rien
    assert blocked.status_code == 429 and blocked.json()["error"] == "rate_limited"
    assert refresh(token_for(kofi)).status_code == 200  # même IP, autre compte


@pytest.mark.django_db
def test_many_accounts_behind_one_carrier_ip(shops):
    """L'ancienne limite (20/h par IP) coupait le 21e client d'un même opérateur."""
    users = [User.objects.create_user(f"2289100{n:04d}") for n in range(40)]
    assert {refresh(token_for(u)).status_code for u in users} == {200}


@pytest.mark.django_db
def test_wide_ip_ceiling_still_applies(monkeypatch):
    limit(monkeypatch, refresh_ip="5/hour")
    assert [refresh("abc").status_code for _ in range(6)] == [401] * 5 + [429]
    assert refresh("abc", ip="10.0.0.2").status_code == 401


@pytest.mark.django_db
def test_nobody_can_burn_the_limit_of_another_account(ama, monkeypatch):
    limit(monkeypatch, refresh_user="2/hour")
    good = RefreshToken.for_user(ama)
    revoked = RefreshToken.for_user(ama)
    revoked.blacklist()
    forged = jwt.encode(good.payload, "x" * 64, algorithm="HS256")
    for _ in range(3):
        assert refresh(forged).status_code == 401 and refresh(str(revoked)).status_code == 401
    assert refresh(str(good)).status_code == 200


def test_default_limits(settings):
    import re
    from pathlib import Path

    example = (Path(settings.BASE_DIR) / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^THROTTLE_REFRESH_USER=30/hour$", example, re.M)
    assert re.search(r"^THROTTLE_REFRESH_IP=300/hour$", example, re.M)
    assert re.search(r"^JWT_REFRESH_GRACE_SECONDS=20$", example, re.M)
