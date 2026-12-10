"""Caso de uso: las ofertas guardadas en tres grupos, nuevas, vistas y descartadas.

El grupo sale del estado de cada oferta (`group_offer`). Dentro de cada grupo,
las ofertas van de la más reciente a la más antigua por `saved_at`. Cada
entrada dice si ya existen el CV y la carta generados.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from job_helper.application.application_draft_store import ApplicationDraftStore
from job_helper.application.offer_state_store import OfferStateStore
from job_helper.application.saved_offer_source import SavedOffer, SavedOfferSource
from job_helper.domain.application_document import ApplicationDocument
from job_helper.domain.offer_retention import block_from_cutoff
from job_helper.domain.offer_state import OfferGroup, group_offer


@dataclass(frozen=True, slots=True)
class ListSavedOffersCommand:
    """Sin campos: el corte sale del reloj."""


@dataclass(frozen=True, slots=True)
class SavedOfferEntry:
    """Lo que la persona ve de una oferta guardada para elegirla."""

    linkedin_id: str
    title: str
    company: str
    has_cv: bool
    has_cover_letter: bool


@dataclass(frozen=True, slots=True)
class SavedOffersOverview:
    """Ofertas guardadas por grupo, de la más reciente a la más antigua."""

    new: tuple[SavedOfferEntry, ...]
    seen: tuple[SavedOfferEntry, ...]
    discarded: tuple[SavedOfferEntry, ...]


def list_saved_offers(
    *,
    offers: SavedOfferSource,
    states: OfferStateStore,
    drafts: ApplicationDraftStore,
    clock: Callable[[], datetime],
) -> Callable[[ListSavedOffersCommand], SavedOffersOverview]:
    def execute(command: ListSavedOffersCommand) -> SavedOffersOverview:
        saved = offers.load_saved_offers(saved_since=block_from_cutoff(clock()))
        known_states = states.load_states()

        groups: dict[OfferGroup, list[SavedOfferEntry]] = {
            group: [] for group in OfferGroup
        }
        seen_ids: set[str] = set()
        for offer in saved:
            if offer.linkedin_id in seen_ids:
                continue
            seen_ids.add(offer.linkedin_id)
            group = group_offer(known_states.get(offer.linkedin_id))
            groups[group].append(_entry(offer, drafts))

        return SavedOffersOverview(
            new=tuple(groups[OfferGroup.NUEVA]),
            seen=tuple(groups[OfferGroup.VISTA]),
            discarded=tuple(groups[OfferGroup.DESCARTADA]),
        )

    return execute


def _entry(offer: SavedOffer, drafts: ApplicationDraftStore) -> SavedOfferEntry:
    found = drafts.find_drafts(offer.linkedin_id)
    return SavedOfferEntry(
        linkedin_id=offer.linkedin_id,
        title=offer.title,
        company=offer.company,
        has_cv=ApplicationDocument.CV in found,
        has_cover_letter=ApplicationDocument.COVER_LETTER in found,
    )
