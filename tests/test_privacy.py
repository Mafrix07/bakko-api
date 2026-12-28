"""Masquage strict : aucune réponse client ne contient cashback_gross, platform_fee ni tickets_deducted."""

from __future__ import annotations

import pathlib

import pytest
from rest_framework import serializers

from apps.common.serializers import ClientResponseSerializer
from apps.tickets.models import MerchantTickets

from .conftest import FORBIDDEN, client_for, keys_deep, m, scan_payload


@pytest.mark.django_db
def test_client_responses_never_expose_billing(ama, merchant_user):
    MerchantTickets.objects.filter(merchant_id="tonton").update(ticket_balance=1000)
    api, shop = client_for(ama), client_for(merchant_user)

    submitted = api.post("/api/v1/scans", scan_payload(2500), format="json")
    decided = shop.post(m(f"scans/{submitted.json()['scan_id']}/decision"), {"accept": True}, format="json")
    assert decided.json()["status"] == "validated"
    # La boutique, elle, voit ce que l'achat lui coûte.
    assert decided.json()["platform_fee"] == 100 and decided.json()["tickets_deducted"] == 35

    order = api.post("/api/v1/orders", {"merchant_id": "tonton", "items": {"shawarma": 1}, "mode": "pickup", "payment": "cash"},
                     format="json")
    client_views = [
        submitted,
        order,
        api.get("/api/v1/wallet"),
        api.get("/api/v1/orders"),
        api.get("/api/v1/me"),
        api.get("/api/v1/me/export"),
        api.get("/api/v1/notices"),
    ]
    for response in client_views:
        assert response.status_code in (200, 201), response.content
        assert "platform_fee" not in response.content.decode()
        assert not (keys_deep(response.json()) & FORBIDDEN), response.request["PATH_INFO"]


def test_client_serializer_refuses_billing_fields_at_definition():
    with pytest.raises(TypeError):
        class Leaky(ClientResponseSerializer):  # noqa: F841
            platform_fee = serializers.IntegerField()


def test_no_model_is_exposed_with_all_fields():
    root = pathlib.Path(__file__).resolve().parent.parent / "apps"
    offenders = [p for p in root.rglob("*.py") if '"__all__"' in p.read_text(encoding="utf-8")
                 and "fields" in p.read_text(encoding="utf-8") and "migrations" not in p.parts]
    assert offenders == []
