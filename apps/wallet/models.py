"""
Grand livre du client : chaque franc gagné ou utilisé.
Solde = lignes validées + demandes d'utilisation en cours (négatives, déjà réservées).
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

LEDGER_KINDS = [(k, k) for k in ("purchase", "order", "bonus", "redeem", "withdraw")]
LEDGER_STATUSES = [(k, k) for k in ("pending", "validated", "refused")]


class LedgerEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10, choices=LEDGER_KINDS)
    merchant = models.ForeignKey("catalog.Merchant", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    amount = models.IntegerField()
    value = models.IntegerField()
    status = models.CharField(max_length=10, choices=LEDGER_STATUSES)
    label = models.CharField(max_length=120)
    detail = models.CharField(max_length=240, null=True, blank=True)
    payout_method = models.CharField(max_length=20, null=True, blank=True)
    scan = models.OneToOneField("scans.Scan", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    order = models.OneToOneField("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    # Clé d'idempotence d'une demande de forfait ou de retrait (null : gains, anciennes demandes, PWA).
    client_uuid = models.UUIDField(null=True, blank=True, unique=True)
    celebrated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ledger"
        indexes = [models.Index(fields=["user", "-created_at"], name="ledger_user_idx")]
        constraints = [
            # Une demande d'utilisation est toujours négative, un gain toujours positif.
            models.CheckConstraint(
                condition=(Q(kind__in=["redeem", "withdraw"], value__lt=0) | Q(kind__in=["purchase", "order", "bonus"], value__gte=0)),
                name="ledger_value_sign",
            ),
        ]


class Notice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10, choices=[(k, k) for k in ("gain", "order", "promo", "info")])
    title = models.CharField(max_length=140)
    body = models.CharField(max_length=400)
    link = models.CharField(max_length=120, null=True, blank=True)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notices"
        indexes = [models.Index(fields=["user", "-created_at"], name="notices_user_idx")]
