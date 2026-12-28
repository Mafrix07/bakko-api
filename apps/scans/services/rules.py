from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings


@dataclass(frozen=True, slots=True)
class ScanRules:
    min_amount: int = 100
    max_amount: int = 500_000
    offline_max_age: timedelta = timedelta(hours=72)
    pending_limit: int = 3
    pending_window: timedelta = timedelta(minutes=30)

    @classmethod
    def from_settings(cls) -> "ScanRules":
        return cls(offline_max_age=timedelta(hours=settings.BAKKO_OFFLINE_MAX_HOURS))
