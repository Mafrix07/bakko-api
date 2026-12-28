"""Catalogue public (boutiques, produits) et lien privé boutique ↔ numéros du personnel."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q


class Category(models.Model):
    id = models.CharField(max_length=40, primary_key=True)
    label = models.CharField(max_length=60)
    icon = models.CharField(max_length=40)
    tint = models.CharField(max_length=20)
    accent = models.CharField(max_length=20)
    sort = models.IntegerField(default=0)

    class Meta:
        db_table = "categories"


class Neighborhood(models.Model):
    name = models.CharField(max_length=60, primary_key=True)
    lat = models.FloatField()
    lng = models.FloatField()
    sort = models.IntegerField(default=0)

    class Meta:
        db_table = "neighborhoods"


class Merchant(models.Model):
    id = models.CharField(max_length=40, primary_key=True)
    name = models.CharField(max_length=80)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="merchants")
    quarter = models.CharField(max_length=60)
    address = models.CharField(max_length=160, default="", blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    rate = models.IntegerField()
    boost_rate = models.IntegerField(null=True, blank=True)
    boost_label = models.CharField(max_length=60, null=True, blank=True)
    rating = models.DecimalField(max_digits=2, decimal_places=1, default=0)
    reviews = models.IntegerField(default=0)
    photo_url = models.CharField(max_length=300, null=True, blank=True)
    icon = models.CharField(max_length=40, default="Store")
    tagline = models.CharField(max_length=160, default="", blank=True)
    hours = models.CharField(max_length=80, default="", blank=True)
    closes_at = models.CharField(max_length=10, default="", blank=True)
    code = models.CharField(max_length=4, unique=True)
    orderable = models.BooleanField(default=False)
    delivery_fee = models.IntegerField(null=True, blank=True)
    delivery_eta = models.CharField(max_length=40, null=True, blank=True)
    pickup_eta = models.CharField(max_length=40, null=True, blank=True)
    phone = models.CharField(max_length=20, default="", blank=True)
    is_new = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "merchants"
        constraints = [
            models.CheckConstraint(condition=Q(rate__gte=1, rate__lte=30), name="merchants_rate_range"),
            models.CheckConstraint(condition=Q(boost_rate__isnull=True) | Q(boost_rate__gte=1, boost_rate__lte=50), name="merchants_boost_range"),
            models.CheckConstraint(condition=Q(code__regex=r"^[0-9]{4}$"), name="merchants_code_4_digits"),
            models.CheckConstraint(condition=Q(delivery_fee__isnull=True) | Q(delivery_fee__gte=0), name="merchants_delivery_fee_positive"),
        ]


class Product(models.Model):
    id = models.CharField(max_length=60, primary_key=True)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name="products")
    name = models.CharField(max_length=80)
    price = models.IntegerField()
    icon = models.CharField(max_length=40, default="Package")
    description = models.CharField(max_length=300, null=True, blank=True)
    popular = models.BooleanField(default=False)
    available = models.BooleanField(default=True)
    sort = models.IntegerField(default=0)

    class Meta:
        db_table = "products"
        constraints = [models.CheckConstraint(condition=Q(price__gt=0), name="products_price_positive")]


class MerchantStaff(models.Model):
    """Numéros autorisés à gérer une boutique. Privé : aucune route ne le lit ni ne l'écrit."""

    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name="staff")
    phone = models.CharField(max_length=11, db_index=True)
    role = models.CharField(max_length=10, default="owner", choices=[("owner", "owner"), ("cashier", "cashier")])

    class Meta:
        db_table = "merchant_staff"
        constraints = [models.UniqueConstraint(fields=["merchant", "phone"], name="merchant_staff_unique")]


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "favorites"
        constraints = [models.UniqueConstraint(fields=["user", "merchant"], name="favorites_unique")]
