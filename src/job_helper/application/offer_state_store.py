"""Puerto del estado de las ofertas, identificadas por su ID de LinkedIn."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from job_helper.domain.offer_state import OfferState


@runtime_checkable
class OfferStateStore(Protocol):
    """Guarda el estado de cada oferta y devuelve los IDs ya conocidos.

    `load_known_ids` cubre todos los estados, sin límite de página.
    `load_states` devuelve el estado de cada ID guardado.
    `mark_state` escribe cualquiera de los estados de `OfferState`;
    `mark_rejected` y `mark_applied` son atajos que delegan en `mark_state`.
    """

    def load_known_ids(self) -> frozenset[str]: ...

    def load_states(self) -> Mapping[str, OfferState]: ...

    def mark_state(self, linkedin_id: str, state: OfferState) -> None: ...

    def mark_rejected(self, linkedin_id: str) -> None: ...

    def mark_applied(self, linkedin_id: str) -> None: ...
