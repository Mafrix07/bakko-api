"""Reprise FIFO : du plus ancien au plus récent, arrêt au premier achat qui ne passe pas."""

from __future__ import annotations

import pytest

from apps.scans.models import Scan
from apps.tickets.models import MerchantTickets, TicketMovement
from apps.tickets.services.billing import BillableItem, plan_settlement, split_of
from apps.wallet.models import LedgerEntry

from .conftest import a, client_for, m, make_user, scan_payload


def item(id_, tickets, at):
    return BillableItem(id=id_, tickets=tickets, order_key=(at,))


class TestPlan:
    def test_stops_at_first_blocking_purchase(self):
        waiting = [item("A", 35, 1), item("B", 70, 2), item("C", 7, 3)]
        plan = plan_settlement(100, waiting)
        # A passe (35) ; B (70) ne passe pas avec 65 → arrêt. C (7) passerait, mais on ne saute personne.
        assert plan.billed == ("A",)
        assert plan.balance == 65

    def test_order_is_by_suspension_time_not_input_order(self):
        plan = plan_settlement(40, [item("late", 10, 9), item("early", 30, 1)])
        assert plan.billed == ("early", "late")

    def test_new_purchase_waits_behind_the_queue(self):
        plan = plan_settlement(100, [item("B", 170, 1)], target=item("new", 5, 2))
        assert plan.billed == ()
        assert plan.target_waits is True

    def test_target_billed_when_queue_clear_and_balance_enough(self):
        plan = plan_settlement(50, [item("A", 20, 1)], target=item("new", 30, 2))
        assert plan.billed == ("A", "new") and plan.balance == 0 and plan.target_waits is False

    def test_balance_never_negative(self):
        with pytest.raises(ValueError):
            plan_settlement(-1, [])
        assert plan_settlement(0, [item("A", 1, 1)]).balance == 0


@pytest.mark.django_db(transaction=True)
def test_recharge_resumes_fifo_and_stops_at_first_blocking(shops, merchant_user, admin_user):
    clients = [make_user(f"2289000010{i}", f"Client{i}") for i in range(4)]
    shop = client_for(merchant_user)
    amounts = [2500, 5000, 500]  # 35, 70 et 7 tickets au taux 10 %
    assert [split_of(x, 10).tickets for x in amounts] == [35, 70, 7]

    scan_ids = []
    for user, amount in zip(clients, amounts, strict=False):
        r = client_for(user).post("/api/v1/scans", scan_payload(amount), format="json")
        assert r.status_code == 201, r.content
        scan_ids.append(r.json()["scan_id"])
        d = shop.post(m(f"scans/{scan_ids[-1]}/decision"), {"accept": True}, format="json")
        assert d.json()["status"] == "suspended_no_tickets"  # solde 0 : en attente

    # Recharge de 100 tickets, validée par l'équipe.
    t = shop.post(m("tickets"), {"count": 100, "payment": "cash"}, format="json")
    assert t.status_code == 201, t.content
    v = client_for(admin_user).post(a(f"ticket-orders/{t.json()['id']}/decision"), {"decision": "validated"}, format="json")
    assert v.status_code == 200, v.content

    status = {s.id.hex: s.status for s in Scan.objects.all()}
    assert status[scan_ids[0].replace("-", "")] == "validated"
    assert status[scan_ids[1].replace("-", "")] == "suspended_no_tickets"  # bloquant
    assert status[scan_ids[2].replace("-", "")] == "suspended_no_tickets"  # abordable, mais derrière
    assert MerchantTickets.objects.get(merchant_id="tonton").ticket_balance == 65
    assert LedgerEntry.objects.get(scan_id=scan_ids[0]).status == "validated"
    assert LedgerEntry.objects.get(scan_id=scan_ids[2]).status == "pending"
    # Journal : +100 puis −35, rien d'autre.
    assert sorted(TicketMovement.objects.values_list("delta", flat=True)) == [-35, 100]

    # Nouvel achat abordable (7 tickets) : il attend aussi son tour.
    r = client_for(clients[3]).post("/api/v1/scans", scan_payload(500), format="json")
    d = shop.post(m(f"scans/{r.json()['scan_id']}/decision"), {"accept": True}, format="json")
    assert d.json()["status"] == "suspended_no_tickets"

    # Seconde recharge : B (70) passe, puis C (7), puis le nouvel achat (7).
    t = shop.post(m("tickets"), {"count": 100, "payment": "cash"}, format="json")
    client_for(admin_user).post(a(f"ticket-orders/{t.json()['id']}/decision"), {"decision": "validated"}, format="json")
    assert set(Scan.objects.values_list("status", flat=True)) == {"validated"}
    assert MerchantTickets.objects.get(merchant_id="tonton").ticket_balance == 165 - 70 - 7 - 7


@pytest.mark.django_db
def test_order_handover_uses_same_rule_as_scan(shops, ama, kofi, merchant_user):
    """Remise d'une commande de 5 000 F = même débit qu'un scan de 5 000 F (70 tickets), même file d'attente."""
    shop = client_for(merchant_user)
    order = client_for(ama).post("/api/v1/orders", {"merchant_id": "tonton", "items": {"shawarma": 2}, "mode": "pickup",
                                                     "payment": "cash"}, format="json")
    assert order.status_code == 201, order.content
    order_id = order.json()["id"]
    for expected in ("accepted", "ready", "done"):
        res = shop.post(m(f"orders/{order_id}/advance"), format="json")
        assert res.json()["status"] == expected
    assert res.json()["billing_status"] == "suspended_no_tickets"  # solde 0

    MerchantTickets.objects.filter(merchant_id="tonton").update(ticket_balance=200)
    scan = client_for(kofi).post("/api/v1/scans", scan_payload(5000), format="json").json()
    decided = shop.post(m(f"scans/{scan['scan_id']}/decision"), {"accept": True}, format="json").json()

    # La commande, plus ancienne, passe d'abord ; puis le scan. 70 + 70 tickets.
    orders = {o["id"]: o for o in shop.get(m("orders")).json()}
    assert orders[order_id]["billing_status"] == "billed"
    assert orders[order_id]["tickets_deducted"] == decided["tickets_deducted"] == split_of(5000, 10).tickets == 70
    assert MerchantTickets.objects.get(merchant_id="tonton").ticket_balance == 60
    assert LedgerEntry.objects.get(order_id=order_id).status == "validated"
