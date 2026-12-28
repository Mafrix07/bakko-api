"""Numéros togolais : stockés sous la forme 228XXXXXXXX (sans +), comme Supabase Auth."""

from __future__ import annotations

import re

_TOGO = re.compile(r"^(?:228)?([79]\d{7})$")


def normalize_togo_phone(raw: str | None) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    match = _TOGO.match(digits)
    return f"228{match.group(1)}" if match else None


def mask_phone(phone: str) -> str:
    """Pour l'affichage interne : 228 90 •• •• 01."""
    return f"{phone[:5]}••••{phone[-2:]}" if len(phone) >= 7 else "••••"
