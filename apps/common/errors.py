"""
Erreurs métier. Le code (snake_case) est le même que celui des fonctions SQL Supabase :
la PWA le traduit déjà (bakko-app/src/lib/errors.ts). Jamais de message interne.
"""

from __future__ import annotations


class DomainError(Exception):
    """Refus métier attendu (montant invalide, solde insuffisant…) → HTTP 400 {"error": code}."""

    status_code = 400

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ConflictError(DomainError):
    status_code = 409


class NotAuthenticatedError(DomainError):
    status_code = 401

    def __init__(self) -> None:
        super().__init__("not_authenticated")


class RateLimitedError(DomainError):
    """Plafond atteint (ex. SMS du jour) : même corps 429 que les limites DRF."""

    status_code = 429

    def __init__(self) -> None:
        super().__init__("rate_limited")


class HiddenResourceError(DomainError):
    """Ressource absente OU hors de portée : même réponse 404 neutre dans les deux cas."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("not_found")
