"""Forfaits et retraits : un même client_uuid ne débite qu'une fois."""

from __future__ import annotations

import threading
import uuid

import pytest
from django.db import IntegrityError, connection, transaction

from apps.wallet.models import LedgerEntry, Notice

from .conftest import a, client_for

URL = "/api/v1/payouts"


def gain(user, amount: int) -> None:
    LedgerEntry.objects.create(user=user, kind="bonus", amount=amount, value=amount, status="validated", label="Gain")


def bundle(**extra) -> dict:
    return {"method": "data", "amount": 1000, "phone": "90000002", "operator": "yas", "client_uuid": str(uuid.uuid4()), **extra}


def balance(user) -> int:
    return client_for(user).get("/api/v1/wallet").json()["balance"]


@pytest.mark.django_db
@pytest.mark.parametrize("body", [bundle(), bundle(method="flooz", amount=10_000, operator=None)])
def test_double_submit_debits_once(ama, body):
    gain(ama, 10_000)  # le retrait vide le solde : le renvoi doit réussir quand même
    api = client_for(ama)
    first, second = api.post(URL, body, format="json"), api.post(URL, body, format="json")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json() == second.json()
    assert balance(ama) == 10_000 - body["amount"]
    assert LedgerEntry.objects.filter(value__lt=0).count() == 1
    assert Notice.objects.filter(user=ama).count() == 1


@pytest.mark.django_db
def test_replay_shows_the_current_state(ama, admin_user):
    gain(ama, 1000)
    api, body = client_for(ama), bundle()
    entry = api.post(URL, body, format="json").json()
    client_for(admin_user).post(a(f"payouts/{entry['id']}/decision"), {"decision": "refused"}, format="json")
    again = api.post(URL, body, format="json")
    assert again.status_code == 200 and again.json()["id"] == entry["id"] and again.json()["status"] == "refused"
    assert balance(ama) == 1000


@pytest.mark.django_db
def test_other_uuid_is_another_request_and_a_refusal_keeps_nothing(ama):
    gain(ama, 1500)
    api, late = client_for(ama), bundle()
    assert api.post(URL, bundle(), format="json").status_code == 201
    assert api.post(URL, late, format="json").json() == {"error": "insufficient_balance"}
    gain(ama, 1000)
    assert api.post(URL, late, format="json").status_code == 201  # l'uuid refusé n'était pas consommé
    assert balance(ama) == 500


@pytest.mark.django_db
def test_uuid_of_someone_else_is_refused(ama, kofi):
    gain(ama, 1000)
    gain(kofi, 1000)
    body = bundle()
    assert client_for(ama).post(URL, body, format="json").status_code == 201
    r = client_for(kofi).post(URL, body, format="json")
    assert r.status_code == 409 and r.json() == {"error": "duplicate_client_uuid"}
    assert balance(kofi) == 1000


@pytest.mark.django_db
def test_uuid_must_be_v4_and_stays_optional(ama):
    gain(ama, 2000)
    api = client_for(ama)
    for bad in ("abc", str(uuid.uuid1())):
        assert api.post(URL, bundle(client_uuid=bad), format="json").status_code == 400
    old = bundle()
    del old["client_uuid"]  # PWA actuelle
    assert [api.post(URL, old, format="json").status_code for _ in range(2)] == [201, 201]


@pytest.mark.django_db
def test_unique_constraint_in_database(ama):
    row = dict(user=ama, kind="redeem", amount=200, value=-200, status="pending", label="F", client_uuid=uuid.uuid4())
    LedgerEntry.objects.create(**row)
    with pytest.raises(IntegrityError), transaction.atomic():
        LedgerEntry.objects.create(**row)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same_account", [True, False])
def test_simultaneous_submits(ama, kofi, same_account):
    gain(ama, 5000)
    gain(kofi, 5000)
    users = [ama] * 4 if same_account else [ama, kofi]
    body, barrier, codes = bundle(), threading.Barrier(len(users)), []

    def send(user):
        try:
            api = client_for(user)
            barrier.wait(10)
            codes.append(api.post(URL, body, format="json").status_code)
        finally:
            connection.close()

    threads = [threading.Thread(target=send, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert sorted(codes) == ([200, 200, 200, 201] if same_account else [201, 409])
    assert LedgerEntry.objects.filter(client_uuid=body["client_uuid"]).count() == 1
