"""Tickets prépayés : solde par boutique, recharges, et journal de chaque mouvement."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class MerchantTickets(models.Model):
    merchant = models.OneToOneField("catalog.Merchant", primary_key=True, on_delete=models.CASCADE, related_name="+")
    ticket_balance = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "merchant_tickets"
        # Garde-fou ultime : la base refuse tout solde négatif.
        constraints = [models.CheckConstraint(condition=Q(ticket_balance__gte=0), name="merchant_tickets_non_negative")]


class TicketOrder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey("catalog.Merchant", on_delete=models.CASCADE, related_name="+")
    tickets_count = models.IntegerField()
    amount_xof = models.IntegerField()
    payment_method = models.CharField(max_length=5, choices=[(k, k) for k in ("mixx", "flooz", "cash")])
    payer_phone = models.CharField(max_length=11, null=True, blank=True)
    status = models.CharField(max_length=10, choices=[(k, k) for k in ("pending", "validated", "refused")], default="pending")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ticket_orders"
        indexes = [models.Index(fields=["merchant", "-created_at"], name="ticket_orders_merchant_idx")]
        constraints = [models.CheckConstraint(condition=Q(tickets_count__gt=0, amount_xof__gt=0), name="ticket_orders_positive")]


class TicketMovement(models.Model):
    """Journal append-only : chaque crédit (recharge) et débit (achat facturé)."""

    id = models.BigAutoField(primary_key=True)
    merchant = models.ForeignKey("catalog.Merchant", on_delete=models.CASCADE, related_name="+")
    delta = models.IntegerField()
    balance_after = models.IntegerField()
    reason = models.CharField(max_length=20, choices=[(k, k) for k in ("recharge", "scan", "order")])
    ref_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ticket_movements"
        indexes = [models.Index(fields=["merchant", "-created_at"], name="ticket_movements_merchant_idx")]
        constraints = [
            models.CheckConstraint(condition=~Q(delta=0) & Q(balance_after__gte=0), name="ticket_movements_sane"),
            # Un achat n'est jamais débité deux fois.
            models.UniqueConstraint(fields=["reason", "ref_id"], name="ticket_movements_once"),
        ]
