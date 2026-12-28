"""Stratégies de retrait (Open/Closed), refus = remboursement, suppression de compte."""

from __future__ import annotations

import pytest

from apps.common.errors import DomainError
from apps.payouts.services.strategies import PayoutRequest, PayoutStrategyRegistry, _WalletStrategy, default_registry
from apps.scans.models import Scan
from apps.tickets.models import MerchantTickets
from apps.wallet.models import LedgerEntry

from .conftest import a, client_for, m, scan_payload


def test_registry_has_the_four_methods():
    assert default_registry().methods == ["call", "data", "flooz", "mixx_by_yas"]


def test_registry_is_open_for_extension():
    class TMoneyStrategy(_WalletStrategy):
        method = "tmoney"
        wallet_label = "T-Money"

    registry = PayoutStrategyRegistry([TMoneyStrategy()])
    plan = registry.get("tmoney").plan(PayoutRequest("tmoney", 10000, "90000002"))
    assert plan.ledger_kind == "withdraw" and plan.label == "Retrait T-Money"


@pytest.mark.parametrize(
    ("req", "code"),
    [
        (PayoutRequest("flooz", 9999, "90000002"), "below_minimum"),
        (PayoutRequest("data", 300, "90000002", "yas"), "invalid_amount"),
        (PayoutRequest("call", 2000, "90000002", "moov"), "invalid_amount"),
        (PayoutRequest("data", 500, "90000002", None), "invalid_operator"),
        (PayoutRequest("mixx_by_yas", 10000, "12345"), "invalid_phone"),
    ],
)
def test_strategy_validation(req, code):
    with pytest.raises(DomainError) as err:
        default_registry().get(req.method).plan(req)
    assert err.value.code == code


@pytest.fixture
def rich_ama(ama, merchant_user):
    """Ama a 1 250 F validés (achat de 12 500 F à 10 %)."""
    MerchantTickets.objects.filter(merchant_id="tonton").update(ticket_balance=10_000)
    r = client_for(ama).post("/api/v1/scans", scan_payload(12500), format="json")
    client_for(merchant_user).post(m(f"scans/{r.json()['scan_id']}/decision"), {"accept": True}, format="json")
    assert client_for(ama).get("/api/v1/wallet").json()["balance"] == 1250
    return ama


@pytest.mark.django_db
def test_payout_reserves_then_refusal_refunds(rich_ama, admin_user):
    api = client_for(rich_ama)
    assert api.post("/api/v1/payouts", {"method": "flooz", "amount": 10000, "phone": "90000002"}, format="json").json() == {
        "error": "insufficient_balance"}
    r = api.post("/api/v1/payouts", {"method": "data", "amount": 1000, "phone": "90000002", "operator": "yas"}, format="json")
    assert r.status_code == 201 and r.json()["value"] == -1000
    assert api.get("/api/v1/wallet").json()["balance"] == 250  # réservé tout de suite

    d = client_for(admin_user).post(a(f"payouts/{r.json()['id']}/decision"), {"decision": "refused", "note": "réseau"}, format="json")
    assert d.json()["status"] == "refused"
    assert api.get("/api/v1/wallet").json()["balance"] == 1250  # rendu


@pytest.mark.django_db
def test_account_deletion_erases_personal_data_and_keeps_shop_books(rich_ama, merchant_user):
    api = client_for(rich_ama)
    pending = api.post("/api/v1/scans", scan_payload(3000), format="json").json()
    assert api.delete("/api/v1/me", {"confirm": "oui"}, format="json").status_code == 400  # confirmation explicite
    assert api.delete("/api/v1/me", {"confirm": "SUPPRIMER"}, format="json").status_code == 204

    assert not LedgerEntry.objects.exists()
    scans = {str(s.id): s for s in Scan.objects.all()}
    assert all(s.user_id is None and s.customer_name == "Client supprimé" for s in scans.values())
    assert scans[pending["scan_id"]].status == "refused"  # plus rien ne sera facturé pour ce compte
    assert any(s.tickets_deducted > 0 for s in scans.values())  # la compta de la boutique reste exacte
    assert client_for(merchant_user).post(m(f"scans/{pending['scan_id']}/decision"), {"accept": True},
                                          format="json").json()["status"] == "refused"
    assert api.get("/api/v1/me").status_code == 401  # compte effacé


@pytest.mark.django_db
def test_deletion_blocked_while_payout_pending(rich_ama):
    api = client_for(rich_ama)
    api.post("/api/v1/payouts", {"method": "call", "amount": 500, "phone": "90000002", "operator": "moov"}, format="json")
    assert api.delete("/api/v1/me", {"confirm": "SUPPRIMER"}, format="json").json() == {"error": "pending_payout"}
