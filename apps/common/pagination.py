"""
Pagination par curseur (« keyset ») : la page suivante part de la dernière ligne reçue.
Contrairement à limit/offset, un achat qui arrive entre deux pages ne décale rien.

Le curseur est opaque pour l'app mais pas secret : il ne donne accès à rien, chaque requête
SQL garde son filtre par compte ou par boutique.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from .errors import DomainError
from .sql import Row

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


@dataclass(frozen=True, slots=True)
class Cursor:
    at: datetime
    id: UUID
    rank: int = 0  # groupe de tri (0 d'abord), pour les listes qui en ont un

    def encode(self) -> str:
        raw = json.dumps([self.rank, self.at.isoformat(), str(self.id)], separators=(",", ":"))
        return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, raw: str) -> "Cursor":
        try:
            if len(raw) > 200:
                raise ValueError
            rank, at, row_id = json.loads(base64.b64decode(raw + "=" * (-len(raw) % 4), altchars=b"-_", validate=True))
            cursor = cls(at=datetime.fromisoformat(at), id=UUID(row_id), rank=rank)
            if type(rank) is not int or rank not in (0, 1) or cursor.at.tzinfo is None:
                raise ValueError
            return cursor
        except (ValueError, TypeError, AttributeError, RecursionError):
            raise DomainError("invalid_cursor") from None


@dataclass(frozen=True, slots=True)
class PageRequest:
    limit: int = DEFAULT_LIMIT
    after: Cursor | None = None

    @classmethod
    def from_query(cls, params) -> "PageRequest":
        """?limit=25&cursor=… ; au-delà de 100, on sert 100."""
        raw_limit, raw_cursor = params.get("limit"), params.get("cursor")
        limit = DEFAULT_LIMIT
        if raw_limit:
            if not (raw_limit.isascii() and raw_limit.isdigit() and len(raw_limit) <= 6 and int(raw_limit) > 0):
                raise DomainError("invalid_limit")
            limit = min(int(raw_limit), MAX_LIMIT)
        return cls(limit, Cursor.decode(raw_cursor) if raw_cursor else None)


@dataclass(frozen=True, slots=True)
class Page:
    rows: list[Row]
    next_cursor: str | None

    @classmethod
    def build(cls, rows: list[Row], page: PageRequest, rank: Callable[[Row], int] = lambda row: 0) -> "Page":
        """`rows` : limit + 1 lignes au plus ; la ligne en trop dit seulement qu'il reste une page."""
        if len(rows) <= page.limit:
            return cls(rows, None)
        rows = rows[: page.limit]
        last = rows[-1]
        return cls(rows, Cursor(last["created_at"], last["id"], rank(last)).encode())
