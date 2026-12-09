"""Puerto de lectura de las ofertas guardadas en la memoria semántica."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class SavedOffer:
    """Oferta guardada que no está bloqueada.

    La descripción no sale en el `repr`, para que no llegue a logs ni a errores.
    """

    linkedin_id: str
    title: str
    company: str
    description: str | None = field(repr=False)
    saved_at: datetime


@runtime_checkable
class SavedOfferSource(Protocol):
    """Devuelve las ofertas guardadas desde un instante.

    Solo las de `saved_at` legible y mayor o igual que `saved_since`, una por
    ID (la copia más reciente), de la más reciente a la más antigua.
    """

    def load_saved_offers(self, *, saved_since: datetime) -> tuple[SavedOffer, ...]: ...
