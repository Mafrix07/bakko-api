"""Données de développement : 2 boutiques, des produits, un gérant de test. Jamais en production."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.catalog.models import Category, Merchant, MerchantStaff, Neighborhood, Product
from apps.tickets.models import MerchantTickets


class Command(BaseCommand):
    help = "Charge un petit catalogue de test (DEBUG uniquement)."

    @transaction.atomic
    def handle(self, **_):
        if not settings.DEBUG:
            raise CommandError("seed_dev est réservé au développement (DJANGO_DEBUG=true).")
        food, _ = Category.objects.update_or_create(id="food", defaults={"label": "Restos", "icon": "Utensils", "tint": "#FFF4E5", "accent": "#F59E0B", "sort": 1})
        beauty, _ = Category.objects.update_or_create(id="beauty", defaults={"label": "Beauté", "icon": "Scissors", "tint": "#F3E8FF", "accent": "#A855F7", "sort": 2})
        for i, (name, lat, lng) in enumerate([
            # Même liste que la PWA (bakko-app/src/data/catalog.ts, neighborhoodCoords) : l'inscription ne propose que celles-ci.
            ("Tokoin", 6.153, 1.222), ("Campus UL", 6.1747, 1.211), ("Hédzranawoé", 6.17, 1.24), ("Agoè", 6.224, 1.201),
            ("Adidogomé", 6.172, 1.16), ("Bè", 6.14, 1.248), ("Baguida", 6.159, 1.327), ("Nyékonakpoè", 6.13, 1.205),
            ("Avedji", 6.19, 1.183), ("Vakpossito", 6.201, 1.172), ("Autre quartier", 6.137, 1.212),
        ]):
            Neighborhood.objects.update_or_create(name=name, defaults={"lat": lat, "lng": lng, "sort": i})
        tonton, _ = Merchant.objects.update_or_create(id="tonton", defaults={
            "name": "Chez Tonton Shawarma", "category": food, "quarter": "Tokoin", "rate": 10, "code": "2048",
            "orderable": True, "delivery_fee": 500, "icon": "Sandwich", "lat": 6.1536, "lng": 1.2215})
        fresh, _ = Merchant.objects.update_or_create(id="freshcut", defaults={
            "name": "Fresh Cut", "category": beauty, "quarter": "Bè", "rate": 6, "code": "3001", "icon": "Scissors", "lat": 6.1402, "lng": 1.2478})
        Product.objects.update_or_create(id="tonton-shawarma", defaults={"merchant": tonton, "name": "Shawarma poulet", "price": 2500, "popular": True})
        Product.objects.update_or_create(id="tonton-jus", defaults={"merchant": tonton, "name": "Jus de bissap", "price": 500})
        MerchantStaff.objects.get_or_create(merchant=tonton, phone="22890000001")
        MerchantStaff.objects.get_or_create(merchant=fresh, phone="22890000003")
        for shop in (tonton, fresh):
            MerchantTickets.objects.get_or_create(merchant=shop, defaults={"ticket_balance": 0})
        self.stdout.write("Catalogue de test chargé : tonton (gérant 90 00 00 01), freshcut (gérant 90 00 00 03).")
