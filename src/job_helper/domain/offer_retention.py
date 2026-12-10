"""Plazo tras el que una oferta guardada queda bloqueada.

Una oferta se bloquea a los 30 días de `saved_at`. El bloqueo no es un campo:
es la fecha.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final

OFFER_BLOCK_AFTER: Final = timedelta(days=30)


def block_from_cutoff(now: datetime) -> datetime:
    """Inicio del bloqueo: `saved_at` anterior a este instante queda bloqueado."""
    return now - OFFER_BLOCK_AFTER
