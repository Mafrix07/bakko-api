"""Scan hors connexion : idempotence par client_uuid, 72 h maximum, horloge future ramenée à now()."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.scans.models import Scan
from apps.wallet.models import LedgerEntry

from .conftest import client_for, iso, scan_payload


@pytest.mark.django_db
def test_double_submit_same_client_uuid_is_idempotent(ama):
    api = client_for(ama)
    payload = scan_payload(2500, mode="OFFLINE", scanned_at=iso(timezone.now() - timedelta(hours=2)))
    first = api.post("/api/v1/scans", payload, format="json")
    second = api.post("/api/v1/scans", payload, format="json")
    assert first.status_code == 201, first.content
    assert second.status_code == 200
    assert first.json() == second.json()
    assert Scan.objects.filter(client_uuid=payload["client_uuid"]).count() == 1
    assert LedgerEntry.objects.filter(kind="purchase").count() == 1


@pytest.mark.django_db
def test_client_uuid_of_someone_else_is_rejected(ama, kofi):
    payload = scan_payload(1000)
    assert client_for(ama).post("/api/v1/scans", payload, format="json").status_code == 201
    r = client_for(kofi).post("/api/v1/scans", payload, format="json")
    assert r.status_code == 409 and r.json() == {"error": "duplicate_client_uuid"}


@pytest.mark.django_db
def test_offline_scan_older_than_72h_is_rejected(ama):
    old = timezone.now() - timedelta(hours=72, minutes=1)
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, mode="OFFLINE", scanned_at=iso(old)), format="json")
    assert r.status_code == 400 and r.json() == {"error": "scan_too_old"}


@pytest.mark.django_db
def test_future_device_clock_is_clamped_to_now(ama):
    before = timezone.now()
    future = before + timedelta(days=3)
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, mode="OFFLINE", scanned_at=iso(future)), format="json")
    assert r.status_code == 201
    scan = Scan.objects.get()
    assert before <= scan.scanned_at_device <= timezone.now()


@pytest.mark.django_db
def test_offline_scan_requires_device_time(ama):
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000, mode="OFFLINE"), format="json")
    assert r.json() == {"error": "invalid_offline_scan"}


@pytest.mark.django_db
@pytest.mark.parametrize("amount", [2500.0, "2500", True, 99, 500001])
def test_amount_must_be_a_strict_int_in_range(ama, amount):
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000) | {"amount": amount}, format="json")
    assert r.status_code == 400
    assert not Scan.objects.exists()


@pytest.mark.django_db
def test_client_uuid_must_be_v4(ama):
    r = client_for(ama).post("/api/v1/scans", scan_payload(1000) | {"client_uuid": str(uuid.uuid1())}, format="json")
    assert r.status_code == 400 and r.json()["error"] == "invalid_request"


@pytest.mark.django_db
def test_too_many_pending_scans(ama):
    api = client_for(ama)
    for _ in range(3):
        assert api.post("/api/v1/scans", scan_payload(1000), format="json").status_code == 201
    assert api.post("/api/v1/scans", scan_payload(1000), format="json").json() == {"error": "too_many_pending"}


@pytest.mark.django_db
def test_merchant_cannot_scan_own_shop(merchant_user):
    from apps.auth_api.models import Profile

    Profile.objects.create(user=merchant_user, first_name="Tonton", neighborhood="Bè", member_no=999, referral_code="BAK-TON999")
    r = client_for(merchant_user).post("/api/v1/scans", scan_payload(1000), format="json")
    assert r.json() == {"error": "own_purchase"}
