"""Commande passée dans l'app, facturée en tickets à la remise (même règle que le scan)."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

ORDER_STATUSES = [(k, k) for k in ("sent", "accepted", "ready", "done", "cancelled")]
# void : facturation abandonnée (compte client supprimé avant la reprise).
BILLING_STATUSES = [(k, k) for k in ("pending", "billed", "suspended_no_tickets", "void")]


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.IntegerField(unique=True)
    merchant = models.ForeignKey("catalog.Merchant", on_delete=models.PROTECT, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    customer_name = models.CharField(max_length=30)
    customer_phone = models.CharField(max_length=11, null=True, blank=True)  # livraison seulement
    lines = models.JSONField()
    subtotal = models.IntegerField()
    delivery_fee = models.IntegerField(default=0)
    total = models.IntegerField()
    cashback = models.IntegerField()
    rate = models.IntegerField()
    mode = models.CharField(max_length=8, choices=[("pickup", "pickup"), ("delivery", "delivery")])
    payment = models.CharField(max_length=5, choices=[(k, k) for k in ("mixx", "flooz", "cash")])
    address = models.CharField(max_length=200, null=True, blank=True)
    # Position partagée par le client, sur clic et pour une livraison seulement (Loi n°2019-014 :
    # minimisation). Visible du client et de la boutique concernée, effacée avec le compte.
    delivery_lat = models.DecimalField(max_digits=8, decimal_places=6, null=True, blank=True)
    delivery_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    delivery_landmark = models.CharField(max_length=120, null=True, blank=True)
    # Précision annoncée par le téléphone (mètres) : le livreur sait s'il peut se fier au point.
    delivery_accuracy_m = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=ORDER_STATUSES, default="sent")
    billing_status = models.CharField(max_length=24, choices=BILLING_STATUSES, default="pending")
    cashback_gross = models.IntegerField(default=0)
    platform_fee = models.IntegerField(default=0)
    tickets_deducted = models.IntegerField(default=0)
    suspended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "orders"
        indexes = [
            models.Index(fields=["merchant", "-created_at"], name="orders_merchant_idx"),
            models.Index(fields=["user", "-created_at"], name="orders_user_idx"),
            models.Index(fields=["merchant", "suspended_at"], condition=Q(billing_status="suspended_no_tickets"), name="orders_suspended_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(subtotal__gt=0, total__gt=0, cashback__gte=0, delivery_fee__gte=0), name="orders_amounts_positive"),
            models.CheckConstraint(condition=Q(cashback_gross__gte=0, platform_fee__gte=0, tickets_deducted__gte=0), name="orders_billing_positive"),
            # Latitude et longitude vont ensemble (NULL ferait passer un CHECK : on l'exclut), dans les bornes du globe.
            models.CheckConstraint(
                condition=(Q(delivery_lat__isnull=True, delivery_lng__isnull=True)
                           | Q(delivery_lat__isnull=False, delivery_lng__isnull=False,
                             delivery_lat__gte=-90, delivery_lat__lte=90, delivery_lng__gte=-180, delivery_lng__lte=180)),
                name="orders_delivery_location_valid",
            ),
            # Précision : seulement avec une position, entre 0 et 50 km.
            models.CheckConstraint(
                condition=(Q(delivery_accuracy_m__isnull=True)
                           | Q(delivery_lat__isnull=False, delivery_accuracy_m__gte=0, delivery_accuracy_m__lte=50000)),
                name="orders_delivery_accuracy_valid",
            ),
        ]
