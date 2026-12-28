"""Position de livraison : facultative, visible du client et de SA boutique seulement, effacée avec le compte."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.orders.models import Order

from .conftest import client_for, m

DELIVERY = {"merchant_id": "tonton", "items": {"shawarma": 1}, "mode": "delivery", "payment": "cash",
            "address": "Tokoin, rue des Palmiers"}
LOME = {"delivery_lat": 6.1319123456, "delivery_lng": 1.2228987654, "delivery_landmark": "  Portail bleu, face pharmacie  "}


@pytest.mark.django_db
def test_location_is_saved_rounded_and_shown_to_owner_and_shop_only(ama, kofi, merchant_user):
    r = client_for(ama).post("/api/v1/orders", {**DELIVERY, **LOME}, format="json")
    assert r.status_code == 201, r.content
    body = r.json()
    # 6 décimales gardées (≈ 11 cm), repère nettoyé
    assert (body["delivery_lat"], body["delivery_lng"]) == (6.131912, 1.222899)
    assert body["delivery_landmark"] == "Portail bleu, face pharmacie"

    mine = client_for(ama).get("/api/v1/orders").json()
    assert mine[0]["delivery_lat"] == 6.131912

    shop = client_for(merchant_user).get(m("orders")).json()
    assert shop[0]["delivery_lng"] == 1.222899 and shop[0]["delivery_landmark"] == "Portail bleu, face pharmacie"

    # Un autre client ne voit pas la commande ; le catalogue public ne parle jamais de position.
    assert client_for(kofi).get("/api/v1/orders").json() == []
    public = APIClient().get("/api/v1/catalog").content.decode()
    assert not any(k in public for k in ("delivery_lat", "delivery_lng", "delivery_landmark", "6.131912"))

    # Droit d'accès : la position fait partie de l'export.
    export = client_for(ama).get("/api/v1/me/export").json()
    assert export["orders"][0]["delivery_lat"] == 6.131912


@pytest.mark.django_db
def test_location_is_optional_and_dropped_for_pickup(ama):
    api = client_for(ama)
    landmark_only = api.post("/api/v1/orders", {**DELIVERY, "delivery_landmark": "Derrière l'église"}, format="json").json()
    assert landmark_only["delivery_lat"] is None and landmark_only["delivery_landmark"] == "Derrière l'église"

    pickup = api.post("/api/v1/orders", {**DELIVERY, **LOME, "mode": "pickup"}, format="json").json()
    assert (pickup["delivery_lat"], pickup["delivery_lng"], pickup["delivery_landmark"]) == (None, None, None)


@pytest.mark.django_db
@pytest.mark.parametrize("bad", [
    {"delivery_lat": 6.13},                                  # latitude sans longitude
    {"delivery_lng": 1.22},                                  # longitude sans latitude
    {"delivery_lat": 90.5, "delivery_lng": 1.22},            # hors du globe
    {"delivery_lat": 6.13, "delivery_lng": -180.01},
    {"delivery_lat": "6.13abc", "delivery_lng": 1.22},
    {"delivery_landmark": "x" * 121},
])
def test_invalid_location_is_refused(ama, bad):
    r = client_for(ama).post("/api/v1/orders", {**DELIVERY, **bad}, format="json")
    assert r.status_code == 400 and r.json()["error"] == "invalid_request"
    assert not Order.objects.exists()


@pytest.mark.django_db
def test_database_refuses_half_a_location(ama):
    client_for(ama).post("/api/v1/orders", {**DELIVERY, **LOME}, format="json")
    with pytest.raises(IntegrityError), transaction.atomic():
        Order.objects.update(delivery_lng=None)  # latitude seule : refusée par la contrainte CHECK


@pytest.mark.django_db
def test_account_deletion_erases_location(ama):
    api = client_for(ama)
    api.post("/api/v1/orders", {**DELIVERY, **LOME}, format="json")
    assert api.delete("/api/v1/me", {"confirm": "SUPPRIMER"}, format="json").status_code == 204
    order = Order.objects.get()
    assert order.user_id is None and order.customer_name == "Client supprimé"
    assert (order.delivery_lat, order.delivery_lng, order.delivery_landmark, order.address) == (None, None, None, None)


# ---------------------------------------------------------------------------
# Précision GPS
# ---------------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("accuracy, expected", [(25, 25), (0, 0), (50_000, 50_000), (None, None)])
def test_accuracy_is_accepted_and_returned(ama, merchant_user, accuracy, expected):
    r = client_for(ama).post("/api/v1/orders", {**DELIVERY, **LOME, "delivery_accuracy_m": accuracy}, format="json")
    assert r.status_code == 201, r.content
    assert r.json()["delivery_accuracy_m"] == expected
    assert client_for(merchant_user).get(m("orders")).json()[0]["delivery_accuracy_m"] == expected


@pytest.mark.django_db
@pytest.mark.parametrize("bad", [-1, 50_001, 12.5, "30", True])
def test_aberrant_accuracy_is_refused(ama, bad):
    r = client_for(ama).post("/api/v1/orders", {**DELIVERY, **LOME, "delivery_accuracy_m": bad}, format="json")
    assert r.status_code == 400 and r.json()["error"] == "invalid_request"
    assert not Order.objects.exists()


@pytest.mark.django_db
def test_accuracy_without_position_is_not_kept(ama):
    body = client_for(ama).post("/api/v1/orders", {**DELIVERY, "delivery_accuracy_m": 40}, format="json").json()
    assert body["delivery_accuracy_m"] is None and body["delivery_lat"] is None


# ---------------------------------------------------------------------------
# Masquage côté boutique une fois la commande terminée
# ---------------------------------------------------------------------------

def _shop_view(merchant_user, order_id):
    return next(o for o in client_for(merchant_user).get(m("orders")).json() if o["id"] == order_id)


@pytest.mark.django_db
def test_shop_loses_coordinates_once_order_is_delivered(ama, merchant_user):
    order = client_for(ama).post("/api/v1/orders", {**DELIVERY, **LOME, "delivery_accuracy_m": 30}, format="json").json()
    shop = client_for(merchant_user)
    for expected in ("accepted", "ready"):
        assert shop.post(m(f"orders/{order['id']}/advance")).json()["status"] == expected
        view = _shop_view(merchant_user, order["id"])
        assert (view["delivery_lat"], view["delivery_accuracy_m"]) == (6.131912, 30)  # en cours : visible

    done = shop.post(m(f"orders/{order['id']}/advance")).json()
    assert done["status"] == "done"
    for view in (done, _shop_view(merchant_user, order["id"])):
        assert (view["delivery_lat"], view["delivery_lng"], view["delivery_accuracy_m"]) == (None, None, None)
        assert view["delivery_landmark"] == "Portail bleu, face pharmacie" and view["address"]  # utile en cas de litige

    # Le client garde l'accès à SES données ; la base n'a rien perdu avant la purge.
    assert client_for(ama).get("/api/v1/orders").json()[0]["delivery_lat"] == 6.131912
    assert Order.objects.get().delivery_lat is not None


@pytest.mark.django_db
def test_shop_loses_coordinates_once_order_is_cancelled(ama, merchant_user):
    order = client_for(ama).post("/api/v1/orders", {**DELIVERY, **LOME}, format="json").json()
    cancelled = client_for(merchant_user).post(m(f"orders/{order['id']}/cancel")).json()
    assert cancelled["status"] == "cancelled" and cancelled["delivery_lat"] is None
    assert _shop_view(merchant_user, order["id"])["delivery_lng"] is None


# ---------------------------------------------------------------------------
# Purge à 30 jours (management command)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_purge_only_touches_orders_closed_more_than_30_days_ago(ama):
    from datetime import timedelta

    from django.core.management import call_command
    from django.utils import timezone

    api = client_for(ama)
    ids = {}
    for name in ("old_done", "old_cancelled", "recent_done", "old_in_progress"):
        ids[name] = api.post("/api/v1/orders", {**DELIVERY, **LOME, "delivery_accuracy_m": 20}, format="json").json()["id"]
    now = timezone.now()
    Order.objects.filter(id=ids["old_done"]).update(status="done", updated_at=now - timedelta(days=31))
    Order.objects.filter(id=ids["old_cancelled"]).update(status="cancelled", updated_at=now - timedelta(days=45))
    Order.objects.filter(id=ids["recent_done"]).update(status="done", updated_at=now - timedelta(days=29))
    Order.objects.filter(id=ids["old_in_progress"]).update(status="accepted", updated_at=now - timedelta(days=60))

    call_command("purge_old_order_locations", "--dry-run")
    assert Order.objects.filter(delivery_lat__isnull=False).count() == 4  # --dry-run n'efface rien

    call_command("purge_old_order_locations")
    rows = {str(o.id): o for o in Order.objects.all()}
    assert len(rows) == 4  # aucune ligne comptable supprimée
    for name in ("old_done", "old_cancelled"):
        o = rows[ids[name]]
        assert (o.delivery_lat, o.delivery_lng, o.delivery_accuracy_m, o.delivery_landmark) == (None, None, None, None)
        assert o.total > 0 and o.address  # le reste de la commande est intact
    for name in ("recent_done", "old_in_progress"):
        o = rows[ids[name]]
        assert o.delivery_lat is not None and o.delivery_accuracy_m == 20 and o.delivery_landmark

    # Idempotente : une 2ᵉ passe ne change rien et ne touche pas updated_at.
    before = Order.objects.get(id=ids["old_done"]).updated_at
    call_command("purge_old_order_locations")
    assert Order.objects.get(id=ids["old_done"]).updated_at == before


@pytest.mark.django_db
def test_database_refuses_accuracy_without_position(ama):
    client_for(ama).post("/api/v1/orders", {**DELIVERY, "delivery_landmark": "Église"}, format="json")
    with pytest.raises(IntegrityError), transaction.atomic():
        Order.objects.update(delivery_accuracy_m=10)
