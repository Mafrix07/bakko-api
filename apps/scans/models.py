"""Achat déclaré en boutique (scan du QR), validé ensuite par le vendeur."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

SCAN_STATUSES = [(k, k) for k in ("pending", "validated", "refused", "suspended_no_tickets")]


class Scan(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    merchant = models.ForeignKey("catalog.Merchant", on_delete=models.PROTECT, related_name="+")
    # null après suppression du compte client : la facturation de la boutique reste exacte.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    customer_name = models.CharField(max_length=30)
    amount = models.IntegerField()
    cashback = models.IntegerField()  # part du client
    rate = models.IntegerField()
    status = models.CharField(max_length=24, choices=SCAN_STATUSES, default="pending")
    new_customer = models.BooleanField(default=False)
    # Facturation (jamais lue par le client)
    cashback_gross = models.IntegerField(default=0)
    platform_fee = models.IntegerField(default=0)
    tickets_deducted = models.IntegerField(default=0)
    # Hors connexion
    mode = models.CharField(max_length=7, choices=[("ONLINE", "ONLINE"), ("OFFLINE", "OFFLINE")], default="ONLINE")
    payment_method = models.CharField(max_length=5, null=True, blank=True)
    client_uuid = models.UUIDField(unique=True)
    scanned_at_device = models.DateTimeField()
    received_at_server = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.UUIDField(null=True, blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "scans"
        indexes = [
            models.Index(fields=["merchant", "-created_at"], name="scans_merchant_idx"),
            models.Index(fields=["user", "-created_at"], name="scans_user_idx"),
            models.Index(fields=["merchant", "suspended_at"], condition=Q(status="suspended_no_tickets"), name="scans_suspended_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=100, amount__lte=500000), name="scans_amount_range"),
            models.CheckConstraint(condition=Q(cashback__gte=0, cashback_gross__gte=0, platform_fee__gte=0, tickets_deducted__gte=0), name="scans_billing_positive"),
            models.CheckConstraint(condition=Q(payment_method__isnull=True) | Q(payment_method__in=["mixx", "flooz", "cash"]), name="scans_payment_method"),
        ]
