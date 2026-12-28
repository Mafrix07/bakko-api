"""
Contrôles de sécurité au démarrage, sans dépendance à Django : appelés par settings.py
(l'API refuse de démarrer) et par le system check `bakko.E001`/`bakko.E002`
(`manage.py check --deploy`). Les messages ne contiennent jamais la valeur d'une clé.
"""

from __future__ import annotations

MIN_KEY_LENGTH = 50
# Pas de motifs courts (« xxx »…) : une vraie clé aléatoire les contiendrait parfois par hasard.
PLACEHOLDERS = ("change-me", "changeme", "change_me", "secret", "django-insecure", "example", "replace-me", "placeholder")

KEY_ERROR = "bakko.E001"
TEST_OTP_ERROR = "bakko.E002"


def key_problems(name: str, value: str | None) -> list[str]:
    if not value:
        return [f"{name} est absente."]
    problems = []
    if len(value) < MIN_KEY_LENGTH:
        problems.append(f"{name} fait moins de {MIN_KEY_LENGTH} caractères.")
    lowered = value.lower()
    if any(word in lowered for word in PLACEHOLDERS):
        problems.append(f"{name} contient une valeur d'exemple : génère une vraie clé aléatoire.")
    return problems


def production_problems(*, debug: bool, secret_key: str | None, jwt_key: str | None, qr_key: str | None,
                        allow_test_otp: bool) -> list[tuple[str, str]]:
    """Liste de (code, message). Vide en DEBUG : ces règles ne visent que la production."""
    if debug:
        return []
    found = [(KEY_ERROR, p) for p in key_problems("DJANGO_SECRET_KEY", secret_key) + key_problems("JWT_SIGNING_KEY", jwt_key)
             + key_problems("BAKKO_QR_SIGNING_KEY", qr_key)]
    if secret_key and jwt_key and secret_key == jwt_key:
        found.append((KEY_ERROR, "DJANGO_SECRET_KEY et JWT_SIGNING_KEY doivent être deux clés différentes."))
    if qr_key and qr_key in (secret_key, jwt_key):
        found.append((KEY_ERROR, "BAKKO_QR_SIGNING_KEY doit être différente des deux autres clés."))
    if allow_test_otp:
        found.append((TEST_OTP_ERROR, "BAKKO_ALLOW_TEST_OTP est interdit en production (connexion sans SMS)."))
    return found


HINT = 'Génère une clé : python -c "import secrets; print(secrets.token_urlsafe(64))"'
