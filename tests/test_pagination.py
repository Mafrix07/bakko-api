"""Pagination par curseur : 25 par défaut, 100 au plus, sans doublon ni trou."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.common.pagination import Cursor
from apps.scans.models import Scan
from apps.wallet.models import LedgerEntry

from .conftest import client_for, m


def add_entries(user, count: int, **extra) -> None:
    rows = LedgerEntry.objects.bulk_create(
        LedgerEntry(**{"user": user, "kind": "bonus", "amount": 10, "value": 10, "status": "validated", "label": "G", **extra})
        for _ in range(count))
    # Dates identiques deux à deux : l'ordre doit rester total grâce à l'id.
    now = timezone.now()
    for i, row in enumerate(rows):
        LedgerEntry.objects.filter(pk=row.pk).update(created_at=now - timedelta(minutes=i // 2))


def add_scans(shop, count: int, status: str = "validated", age: timedelta = timedelta()) -> list[str]:
    rows = Scan.objects.bulk_create(
        Scan(merchant=shop, customer_name="Ama", amount=1000, cashback=100, rate=10, status=status,
             client_uuid=uuid.uuid4(), scanned_at_device=timezone.now()) for _ in range(count))
    now = timezone.now()
    for i, row in enumerate(rows):
        Scan.objects.filter(pk=row.pk).update(created_at=now - age - timedelta(minutes=i // 2))
    return [str(r.pk) for r in rows]


def walk(api, url: str, key: str, limit: int) -> list[list[dict]]:
    pages, cursor = [], ""
    while cursor is not None:
        body = api.get(url, {"limit": limit, "cursor": cursor}).json()
        pages.append(body[key])
        cursor = body["next_cursor"]
        assert len(pages) < 50
    return pages


@pytest.mark.django_db
def test_wallet_pages_and_totals(ama):
    add_entries(ama, 130)
    add_entries(ama, 3, status="pending", value=7)
    api = client_for(ama)
    first = api.get("/api/v1/wallet").json()
    assert len(first["entries"]) == 25 and first["next_cursor"]
    # Les totaux portent sur tout le grand livre, pas sur la page.
    assert first["balance"] == 1300 and first["pending_gains"] == 21
    assert len(api.get("/api/v1/wallet?limit=5000").json()["entries"]) == 100

    pages = walk(api, "/api/v1/wallet", "entries", 40)
    assert [len(p) for p in pages] == [40, 40, 40, 13]
    rows = [e for p in pages for e in p]
    assert len({e["id"] for e in rows}) == 133
    assert [e["created_at"] for e in rows] == sorted((e["created_at"] for e in rows), reverse=True)


@pytest.mark.django_db
def test_exact_page_has_no_next_cursor(ama):
    add_entries(ama, 25)
    body = client_for(ama).get("/api/v1/wallet").json()
    assert len(body["entries"]) == 25 and body["next_cursor"] is None


@pytest.mark.django_db
def test_new_entry_between_two_pages_shifts_nothing(ama):
    add_entries(ama, 30)
    api = client_for(ama)
    first = api.get("/api/v1/wallet").json()
    LedgerEntry.objects.create(user=ama, kind="bonus", amount=1, value=1, status="validated", label="Nouveau")
    second = api.get("/api/v1/wallet", {"cursor": first["next_cursor"]}).json()
    assert len(second["entries"]) == 5
    assert not {e["id"] for e in first["entries"]} & {e["id"] for e in second["entries"]}


@pytest.mark.django_db
def test_cursor_never_crosses_accounts(ama, kofi):
    add_entries(ama, 30)
    cursor = client_for(ama).get("/api/v1/wallet").json()["next_cursor"]
    assert client_for(kofi).get("/api/v1/wallet", {"cursor": cursor}).json()["entries"] == []


@pytest.mark.django_db
def test_merchant_scans_pages_pending_first(shops, merchant_user):
    shop = shops["tonton"]
    add_scans(shop, 60)
    waiting = add_scans(shop, 30, "pending", age=timedelta(days=3))  # plus anciens que tout le reste
    blocked = add_scans(shop, 2, "suspended_no_tickets", age=timedelta(days=40))
    add_scans(shop, 4, age=timedelta(days=9))  # hors de la semaine affichée
    add_scans(shops["fresh"], 5)
    api = client_for(merchant_user)
    first = api.get(m("scans")).json()
    assert len(first["results"]) == 25 and {s["status"] for s in first["results"]} == {"pending"}
    assert len(api.get(m("scans?limit=101")).json()["results"]) == 92

    pages = walk(api, m("scans"), "results", 20)
    rows = [s for p in pages for s in p]
    assert len(rows) == len({s["id"] for s in rows}) == 92
    assert {s["id"] for s in rows[:30]} == set(waiting)
    assert {s["id"] for s in rows[-2:]} == set(blocked)
    assert {s["merchant_id"] for s in rows} == {"tonton"}


@pytest.mark.django_db
def test_merchant_scans_limit_is_capped_at_100(shops, merchant_user):
    add_scans(shops["tonton"], 105)
    body = client_for(merchant_user).get(m("scans?limit=1000")).json()
    assert len(body["results"]) == 100 and body["next_cursor"]


@pytest.mark.django_db
def test_bad_parameters_are_refused(ama, merchant_user):
    naive = Cursor(at=timezone.now().replace(tzinfo=None), id=uuid.uuid4()).encode()
    wrong_rank = Cursor(at=timezone.now(), id=uuid.uuid4(), rank=7).encode()
    for api, url in ((client_for(ama), "/api/v1/wallet"), (client_for(merchant_user), m("scans"))):
        for limit in ("0", "-1", "abc", "2.5", "²"):
            r = api.get(url, {"limit": limit})
            assert r.status_code == 400 and r.json() == {"error": "invalid_limit"}, limit
        for cursor in ("abc", "é", "W10", "bnVsbA", naive, wrong_rank, "A" * 5000):
            r = api.get(url, {"cursor": cursor})
            assert r.status_code == 400 and r.json() == {"error": "invalid_cursor"}, cursor
