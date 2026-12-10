"""Caso de uso: marcar ofertas guardadas como vistas o descartadas.

Solo se marcan los IDs que son ofertas guardadas; los demás se devuelven aparte
sin escribir nada. Marcar solo cambia el estado y su fecha de marcado: no toca
los datos guardados de la oferta.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from job_helper.application.offer_state_store import OfferStateStore
from job_helper.application.saved_offer_source import SavedOfferSource
from job_helper.domain.offer_retention import block_from_cutoff
from job_helper.domain.offer_state import OfferState, ensure_markable


@dataclass(frozen=True, slots=True)
class MarkSavedOffersCommand:
    """IDs que se marcan y el estado que se les escribe."""

    linkedin_ids: tuple[str, ...]
    state: OfferState


@dataclass(frozen=True, slots=True)
class MarkedOffers:
    """IDs marcados e IDs que no son ofertas guardadas, en el orden pedido."""

    marked: tuple[str, ...]
    unknown: tuple[str, ...]


def mark_saved_offers(
    *,
    offers: SavedOfferSource,
    states: OfferStateStore,
    clock: Callable[[], datetime],
) -> Callable[[MarkSavedOffersCommand], MarkedOffers]:
    def execute(command: MarkSavedOffersCommand) -> MarkedOffers:
        ensure_markable(command.state)
        requested = tuple(dict.fromkeys(command.linkedin_ids))
        if not requested:
            return MarkedOffers(marked=(), unknown=())

        saved_ids = {
            offer.linkedin_id
            for offer in offers.load_saved_offers(
                saved_since=block_from_cutoff(clock())
            )
        }
        marked: list[str] = []
        unknown: list[str] = []
        for linkedin_id in requested:
            if linkedin_id not in saved_ids:
                unknown.append(linkedin_id)
                continue
            states.mark_state(linkedin_id, command.state)
            marked.append(linkedin_id)
        return MarkedOffers(marked=tuple(marked), unknown=tuple(unknown))

    return execute
