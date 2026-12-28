"""
Corrections d'audit : refus de démarrer en production avec une configuration dangereuse
(OTP de test, clés faibles) et plafond global de SMS par jour.
"""

from __future__ import annotations

import logging
import os
import secrets
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from rest_framework.test import APIClient

from apps.auth_api.gateways.sms import MemorySmsGateway
from apps.auth_api.services.sms_quota import SmsDailyQuota
from apps.common.checks import bakko_production_settings
from apps.common.sql import fetch_value

API_DIR = Path(__file__).resolve().parent.parent


def strong_key() -> str:
    return secrets.token_urlsafe(64)


# ---------------------------------------------------------------------------
# 1 et 2. Refus de démarrer : vrai chargement de settings.py dans un processus neuf.
# ---------------------------------------------------------------------------


def load_settings(**overrides: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "false",
        "DJANGO_ALLOWED_HOSTS": "bakko.example",
        "DJANGO_SECRET_KEY": strong_key(),
        "JWT_SIGNING_KEY": strong_key(),
        "BAKKO_QR_SIGNING_KEY": strong_key(),
        "BAKKO_ALLOW_TEST_OTP": "false",
        "BAKKO_SMS_GATEWAY": "disabled",
        "BAKKO_MERCHANT_PREFIX": "m-test-4k8w2p",
        "BAKKO_ADMIN_PREFIX": "c-test-7h3n5r",
        "PYTHONIOENCODING": "utf-8",
        **overrides,
    }
    return subprocess.run(
        [sys.executable, "-c", "from django.conf import settings; settings.DEBUG; print('STARTED')"],
        cwd=API_DIR, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )


def assert_refused(result: subprocess.CompletedProcess, *fragments: str) -> None:
    assert result.returncode != 0 and "STARTED" not in result.stdout, result.stdout
    assert "ImproperlyConfigured" in result.stderr, result.stderr[-2000:]
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr[-2000:]


def test_production_starts_with_safe_settings():
    result = load_settings()
    assert result.returncode == 0 and "STARTED" in result.stdout, result.stderr[-2000:]


def test_production_refuses_test_otp():
    assert_refused(load_settings(BAKKO_ALLOW_TEST_OTP="true"), "BAKKO_ALLOW_TEST_OTP")


def test_debug_still_allows_test_otp():
    result = load_settings(DJANGO_DEBUG="true", BAKKO_ALLOW_TEST_OTP="true")
    assert result.returncode == 0 and "STARTED" in result.stdout, result.stderr[-2000:]


@pytest.mark.parametrize("name", ["DJANGO_SECRET_KEY", "JWT_SIGNING_KEY", "BAKKO_QR_SIGNING_KEY"])
def test_production_refuses_short_key(name):
    short = secrets.token_urlsafe(64)[:49]
    result = load_settings(**{name: short})
    assert_refused(result, name, "moins de 50 caractères")
    assert short not in result.stderr  # la clé n'apparaît jamais dans le message


@pytest.mark.parametrize("name", ["DJANGO_SECRET_KEY", "JWT_SIGNING_KEY", "BAKKO_QR_SIGNING_KEY"])
@pytest.mark.parametrize("placeholder", ["change-me", "django-insecure-", "my-secret-"])
def test_production_refuses_placeholder_key(name, placeholder):
    assert_refused(load_settings(**{name: placeholder + strong_key()}), name, "valeur d'exemple")


def test_production_refuses_identical_keys():
    key = strong_key()
    assert_refused(load_settings(DJANGO_SECRET_KEY=key, JWT_SIGNING_KEY=key), "deux clés différentes")
    assert_refused(load_settings(BAKKO_QR_SIGNING_KEY=key, JWT_SIGNING_KEY=key), "BAKKO_QR_SIGNING_KEY doit être différente")


@pytest.mark.parametrize("name", ["DJANGO_SECRET_KEY", "JWT_SIGNING_KEY", "BAKKO_QR_SIGNING_KEY"])
def test_missing_key_is_refused(name):
    assert_refused(load_settings(**{name: ""}), name)


# ---------------------------------------------------------------------------
# Même règles dans `manage.py check --deploy` (system check bakko.E001 / E002).
# ---------------------------------------------------------------------------


def error_ids(settings) -> set[str]:
    return {e.id for e in bakko_production_settings(None)}


def test_deploy_check_flags_short_keys_and_test_otp(settings):
    settings.DEBUG = False
    settings.SECRET_KEY = "x" * 49
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "SIGNING_KEY": strong_key()}
    settings.BAKKO_ALLOW_TEST_OTP = True
    assert error_ids(settings) == {"bakko.E001", "bakko.E002"}

    with pytest.raises(SystemCheckError) as exc:
        call_command("check", deploy=True)
    assert "bakko.E001" in str(exc.value) and "bakko.E002" in str(exc.value)


def test_deploy_check_flags_short_jwt_key(settings):
    settings.DEBUG = False
    settings.SECRET_KEY = strong_key()
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "SIGNING_KEY": "court"}
    settings.BAKKO_ALLOW_TEST_OTP = False
    with pytest.raises(SystemCheckError, match="JWT_SIGNING_KEY"):
        call_command("check", deploy=True)


def test_deploy_check_is_clean_with_safe_settings(settings):
    settings.DEBUG = False
    settings.SECRET_KEY = strong_key()
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "SIGNING_KEY": strong_key()}
    settings.BAKKO_ALLOW_TEST_OTP = False
    assert error_ids(settings) == set()


def test_example_env_is_safe_for_production():
    """Le modèle copié pour la production n'active pas l'OTP de test, et ses numéros de test n'ont aucun rôle."""
    example = (API_DIR / ".env.example").read_text(encoding="utf-8")
    values = dict(line.split("=", 1) for line in example.splitlines() if line and not line.startswith("#") and "=" in line)
    assert values["BAKKO_ALLOW_TEST_OTP"] == "false"
    test_numbers = {pair.split("=")[0] for pair in values["BAKKO_TEST_OTP"].split(",")}
    seed = (API_DIR / "apps/catalog/management/commands/seed_dev.py").read_text(encoding="utf-8")
    assert all(number not in seed for number in test_numbers)
    assert all(number.startswith("228990") for number in test_numbers)


# ---------------------------------------------------------------------------
# 3. Plafond global de SMS par jour.
# ---------------------------------------------------------------------------


class FixedClock:
    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


def test_quota_blocks_after_limit_and_warns_once(caplog):
    clock = FixedClock(datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc))
    quota = SmsDailyQuota(3, cache, clock)
    with caplog.at_level(logging.WARNING, logger="bakko.security"):
        assert [quota.try_consume() for _ in range(6)] == [True, True, True, False, False, False]
        # Un autre processus (nouvelle instance, même cache) ne relogue pas l'alerte.
        assert SmsDailyQuota(3, cache, clock).try_consume() is False
    warnings = [r for r in caplog.records if "sms_daily_limit_reached" in r.getMessage()]
    assert len(warnings) == 1
    assert "2289" not in warnings[0].getMessage()


def test_quota_resets_on_next_day_in_lome_time():
    clock = FixedClock(datetime(2026, 12, 19, 23, 30, tzinfo=timezone.utc))  # 23 h 30 à Lomé (UTC+0)
    quota = SmsDailyQuota(1, cache, clock)
    assert quota.try_consume() is True
    assert quota.try_consume() is False
    clock.current += timedelta(minutes=31)  # 00 h 01 le lendemain
    assert quota.try_consume() is True


@pytest.fixture
def sms_outbox(monkeypatch, settings):
    gateway = MemorySmsGateway()
    monkeypatch.setattr("config.container.build_sms_gateway", lambda: gateway)
    settings.BAKKO_SMS_DAILY_GLOBAL_LIMIT = 2
    return gateway.outbox


def request_code(api: APIClient, phone: str):
    return api.post("/api/v1/auth/otp/request", {"phone": phone}, format="json")


def test_daily_sms_limit_returns_429_without_sending(shops, sms_outbox):
    api = APIClient()
    assert request_code(api, "90000011").status_code == 202
    assert request_code(api, "90000012").status_code == 202
    assert len(sms_outbox) == 2

    blocked = request_code(api, "90000013")
    assert blocked.status_code == 429
    assert blocked.json() == {"error": "rate_limited"}  # même corps neutre que les limites DRF
    assert len(sms_outbox) == 2  # aucun SMS de plus
    assert fetch_value("select count(*) from otp_challenges where phone = %s", ["22890000013"]) == 0


def test_daily_sms_limit_keeps_the_pending_code(shops, sms_outbox):
    """Un refus ne remplace pas le code déjà envoyé : la personne peut encore se connecter."""
    api = APIClient()
    assert request_code(api, "90000011").status_code == 202
    assert request_code(api, "90000012").status_code == 202
    assert request_code(api, "90000011").status_code == 429
    code = sms_outbox[0][1].split("code est ")[1][:6]
    r = api.post("/api/v1/auth/otp/verify", {"phone": "90000011", "code": code}, format="json")
    assert r.status_code == 200 and "access" in r.json()


def test_test_numbers_do_not_consume_the_sms_quota(shops, sms_outbox):
    api = APIClient()
    assert request_code(api, "90000011").status_code == 202
    assert request_code(api, "90000012").status_code == 202
    assert request_code(api, "90000002").status_code == 202  # numéro de test (conftest) : pas de SMS
    assert len(sms_outbox) == 2
