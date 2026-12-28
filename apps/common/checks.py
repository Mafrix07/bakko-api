"""
`manage.py check --deploy` : mêmes règles que le refus de démarrer de settings.py.
Couvre aussi des réglages modifiés après le chargement (tests, override_settings).
"""

from __future__ import annotations

from django.conf import settings
from django.core.checks import Error, Tags, register

from config.security import HINT, production_problems


@register(Tags.security, deploy=True)
def bakko_production_settings(app_configs, **kwargs):
    problems = production_problems(
        debug=settings.DEBUG,
        secret_key=settings.SECRET_KEY,
        jwt_key=settings.SIMPLE_JWT.get("SIGNING_KEY"),
        qr_key=settings.BAKKO_QR_SIGNING_KEY,
        allow_test_otp=settings.BAKKO_ALLOW_TEST_OTP,
    )
    return [Error(message, hint=HINT if code == "bakko.E001" else None, id=code) for code, message in problems]
