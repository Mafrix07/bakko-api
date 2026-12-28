from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.auth_api.repositories.otp import PostgresOtpRepository


class Command(BaseCommand):
    help = "Efface les codes OTP expirés (à planifier, ex. toutes les heures)."

    def handle(self, **_):
        n = PostgresOtpRepository().purge_expired(timezone.now())
        self.stdout.write(f"{n} code(s) effacé(s).")
