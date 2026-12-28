"""
Plafond global de SMS par jour (heure de Lomé), contre le « SMS pumping » : des robots
qui demandent des codes pour des milliers de numéros différents font exploser la facture.

Compteur dans le cache Django, incrément atomique : avec Redis (CACHE_URL), il est partagé
par tous les processus. Avec le cache locmem de développement, il est compté par processus.
"""

from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from django.core.cache import BaseCache

from apps.common.clock import Clock

logger = logging.getLogger("bakko.security")

LOME = ZoneInfo("Africa/Lome")
KEY_TTL_SECONDS = 48 * 3600  # le compteur d'un jour disparaît de lui-même


class SmsDailyQuota:
    def __init__(self, limit: int, cache: BaseCache, clock: Clock) -> None:
        self._limit = limit
        self._cache = cache
        self._clock = clock

    def try_consume(self) -> bool:
        """Réserve un envoi. False si le plafond du jour est atteint (rien n'est alors envoyé)."""
        day = self._clock.now().astimezone(LOME).date().isoformat()
        key = f"bakko:sms:{day}"
        self._cache.add(key, 0, KEY_TTL_SECONDS)  # crée le compteur s'il n'existe pas (atomique)
        try:
            sent = self._cache.incr(key)
        except ValueError:  # clé expirée entre add et incr
            self._cache.add(key, 0, KEY_TTL_SECONDS)
            sent = self._cache.incr(key)
        if sent <= self._limit:
            return True
        # Une seule alerte par jour, même avec plusieurs processus (add n'écrit que si la clé est absente).
        if self._cache.add(f"bakko:sms:warned:{day}", 1, KEY_TTL_SECONDS):
            logger.warning("sms_daily_limit_reached day=%s limit=%s", day, self._limit)
        return False
