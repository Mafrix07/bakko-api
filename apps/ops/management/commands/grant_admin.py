"""Seul moyen de donner (ou retirer) le rôle équipe Bakko : en ligne de commande, sur le serveur."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.auth_api.models import User
from apps.common.phone import normalize_togo_phone
from apps.ops.models import AdminGrant


class Command(BaseCommand):
    help = "Donne le rôle équipe Bakko à un numéro déjà connecté une fois (--revoke pour le retirer)."

    def add_arguments(self, parser):
        parser.add_argument("phone")
        parser.add_argument("--note", default="")
        parser.add_argument("--revoke", action="store_true")

    @transaction.atomic
    def handle(self, phone, note, revoke, **_):
        normalized = normalize_togo_phone(phone)
        if normalized is None:
            raise CommandError("Numéro togolais invalide.")
        user = User.objects.filter(phone=normalized).first()
        if user is None:
            raise CommandError("Aucun compte pour ce numéro : il doit se connecter une fois d'abord.")
        if revoke:
            AdminGrant.objects.filter(user=user).delete()
            self.stdout.write("Rôle retiré.")
        else:
            AdminGrant.objects.update_or_create(user=user, defaults={"note": note[:80]})
            self.stdout.write("Rôle accordé.")
