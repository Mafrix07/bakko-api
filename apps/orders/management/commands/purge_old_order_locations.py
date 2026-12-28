"""
Loi n°2019-014 (minimisation) : efface la position de livraison des commandes terminées.

    python manage.py purge_old_order_locations            # remises ou annulées depuis plus de 30 jours
    python manage.py purge_old_order_locations --days 7
    python manage.py purge_old_order_locations --dry-run  # compte sans rien effacer

À planifier une fois par jour (cron ou timer systemd : voir README).
"""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.common.sql import fetch_value
from apps.orders.repositories.orders import PostgresOrderRepository

DEFAULT_DAYS = 30


class Command(BaseCommand):
    help = "Efface position, précision et repère des commandes remises ou annulées depuis plus de N jours (30 par défaut)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="Âge minimal, en jours, depuis la remise ou l'annulation.")
        parser.add_argument("--dry-run", action="store_true", help="Compte les commandes concernées sans rien effacer.")

    def handle(self, *, days: int, dry_run: bool, **_):
        if days < 1:
            raise CommandError("--days doit valoir au moins 1.")
        cutoff = timezone.now() - timedelta(days=days)
        if dry_run:
            n = fetch_value(
                "select count(*) from orders where status in ('done', 'cancelled') and updated_at < %s"
                " and (delivery_lat is not null or delivery_lng is not null"
                "      or delivery_accuracy_m is not null or delivery_landmark is not null)",
                [cutoff],
            )
            self.stdout.write(f"{n} commande(s) à purger (rien n'a été effacé).")
            return
        with transaction.atomic():
            n = PostgresOrderRepository().purge_locations(cutoff)
        self.stdout.write(f"{n} commande(s) : position de livraison effacée.")
